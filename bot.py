"""
Telegram Bot — Excel & Sheets Assistant Menu
=============================================
Bot នេះបង្ហាញ Inline Keyboard menu (ដូចគំរូក្នុងរូបភាព) សម្រាប់ជ្រើសរើស
prompt ផ្សេងៗទាក់ទងនឹង Excel & Sheets ។ ពេលអ្នកប្រើប្រាស់ចុចប៊ូតុងណាមួយ
bot នឹងសួរព័ត៌មានបន្ថែម រួចផ្ញើ prompt នោះទៅ Claude API ដើម្បីទទួលបានចម្លើយ។

Categories ត្រូវបានរក្សាទុកនៅក្នុង categories.json (តាមរយៈ categories_store.py)
ដូច្នេះអ្នកគ្រប់គ្រង (admin) អាចបន្ថែម/កែ/លុប category បានដោយផ្ទាល់ពី Telegram
(ពាក្យបញ្ជា /admin) ដោយមិនចាំបាច់ restart bot។

តម្រូវការ (Requirements):
    pip install python-telegram-bot==21.* anthropic python-dotenv

របៀបប្រើ (Setup):
    1. បង្កើត bot token ពី @BotFather ក្នុង Telegram
    2. បង្កើត API key ពី https://console.anthropic.com
    3. បង្កើតឯកសារ .env (មើលឧទាហរណ៍ខាងក្រោម) ដាក់ក្នុងថតតែមួយជាមួយ bot.py:
           TELEGRAM_BOT_TOKEN=xxxxxxxxxx
           ANTHROPIC_API_KEY=xxxxxxxxxx
           ADMIN_USER_IDS=123456789,987654321
    4. រត់ bot: python bot.py

ការប្រើក្នុង Group ដែលបើក Topics (Forum mode):
    1. បន្ថែម Bot ចូល Group (Add Member → ស្វែងរក username របស់ Bot)
    2. តែងតាំង Bot ជា Admin (យ៉ាងតិចត្រូវមាន "Send Messages") — ចាំបាច់ ព្រោះ
       Telegram Privacy Mode (លំនាំដើមបើកនៅ @BotFather) រារាំង Bot មិនឲ្យឃើញសារ
       ធម្មតា (មិនមែន /command) ក្នុង Group ទេ លុះត្រាតែ Bot ជា Admin ឬបិទ
       Privacy Mode ដោយដៃតាម @BotFather → /setprivacy → Disable
    3. វាយ /admin ក្នុង Topic ណាមួយ — Bot នឹងឆ្លើយតបនៅក្នុង Topic ដដែល
       ដោយស្វ័យប្រវត្តិ (python-telegram-bot ចាប់ផ្ដើមពី v21.1 រក្សា
       message_thread_id ជានិច្ចនៅពេល reply)
"""

import os
import logging
from typing import Any

from dotenv import load_dotenv

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MaybeInaccessibleMessage,
    Message,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import anthropic

import categories_store

# ─────────────────────────────────────────────────────────────
# ការកំណត់ដំបូង (Setup)
# ─────────────────────────────────────────────────────────────
load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

ADMIN_USER_IDS: set[int] = {
    int(x) for x in os.getenv("ADMIN_USER_IDS", "").split(",") if x.strip().isdigit()
}

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# StateKey = (chat_id, message_thread_id)។ message_thread_id ត្រូវដាក់បញ្ចូល
# ព្រោះក្នុង Group ដែលបើក Topics ("Forum mode") គ្រប់ topic សុទ្ធតែប្រើ chat_id
# តែមួយរួមគ្នា — បើគ្មាន thread_id ស្ថានភាពនៅ topic មួយនឹងច្របល់ជាមួយ topic ផ្សេងទៀត។
# ក្នុង private chat ធម្មតា message_thread_id គឺ None ជានិច្ច។
StateKey = tuple[int, int | None]

# ចងចាំថាអ្នកប្រើកំពុងស្ថិតក្នុងជំហានផ្ញើ prompt សម្រាប់ប្រភេទណាមួយ (StateKey -> category_key)
user_pending_prompt: dict[StateKey, str] = {}

# ចងចាំស្ថានភាព admin ដែលកំពុងរង់ចាំសារបន្ទាប់ (StateKey -> {"action": ..., ...})
admin_pending_action: dict[StateKey, dict[str, Any]] = {}

PAGE_SIZE = 8


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_USER_IDS


def _thread_id_of(message: MaybeInaccessibleMessage | None) -> int | None:
    """message_thread_id មានតែលើ Message ធម្មតា — MaybeInaccessibleMessage
    (ដែលអាចជា InaccessibleMessage ក្នុងករណី callback query លើសារចាស់ៗ) គ្មាន field នេះទេ។"""
    return message.message_thread_id if isinstance(message, Message) else None


# ─────────────────────────────────────────────────────────────
# មុខងារជំនួយ — Public menu (Helper functions)
# ─────────────────────────────────────────────────────────────

def build_menu_keyboard(page: int = 0) -> InlineKeyboardMarkup:
    """បង្កើត Inline Keyboard មួយទំព័រ ដោយផ្អែកលើ categories ក្នុង storage"""
    categories = categories_store.load_categories()
    start = page * PAGE_SIZE
    end = start + PAGE_SIZE
    items = categories[start:end]

    buttons: list[list[InlineKeyboardButton]] = []
    if page == 0:
        # ប៊ូតុងសាកល្បង — មិនទាន់មានមុខងារពិតប្រាកដទេ សម្រាប់តេស layout ប៉ុណ្ណោះ
        buttons.append([InlineKeyboardButton("🎬 VIDEO TOOL REVIT", callback_data="test:video_tool_revit")])

    buttons += [
        [InlineKeyboardButton(f"• {item['label']}", callback_data=f"item:{item['key']}")]
        for item in items
    ]

    # ជួរប៊ូតុងរុករក (Previous / Next)
    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️", callback_data=f"page:{page - 1}"))
    if end < len(categories):
        nav_row.append(InlineKeyboardButton("➡️", callback_data=f"page:{page + 1}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton("🏠 ត្រឡប់ទំព័រដើម", callback_data="home")])

    return InlineKeyboardMarkup(buttons)


def find_item(key: str) -> dict[str, Any] | None:
    return categories_store.find_category(key)


async def ask_claude(system_prompt: str, user_message: str) -> str:
    """ផ្ញើសំណួរទៅ Claude API ហើយត្រឡប់ចម្លើយជា text"""
    try:
        response = claude_client.messages.create(
            model="claude-opus-4-8",
            max_tokens=1000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        parts = [block.text for block in response.content if block.type == "text"]
        return "\n".join(parts) if parts else "សូមអភ័យទោស មិនមានចម្លើយត្រឡប់មកទេ។"
    except Exception as exc:  # noqa: BLE001
        logger.exception("Claude API error")
        return f"⚠️ មានបញ្ហាក្នុងការទាក់ទង AI៖ {exc}"


def home_menu_text() -> str:
    categories = categories_store.load_categories()
    return (
        "🆘 <b>ជំនួយពិសេស</b>\n"
        "📊 <b>Excel &amp; Sheets</b> "
        f"({len(categories)})\n\n"
        "ចុច prompt ដើម្បីបើកពេញ៖"
    )


# ─────────────────────────────────────────────────────────────
# មុខងារជំនួយ — Admin panel (Helper functions)
# ─────────────────────────────────────────────────────────────

def build_admin_home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📋 មើលបញ្ជី Categories", callback_data="admin:list")],
            [InlineKeyboardButton("➕ បន្ថែម Category ថ្មី", callback_data="admin:add")],
        ]
    )


def build_admin_list_keyboard(page: int = 0) -> InlineKeyboardMarkup:
    categories = categories_store.load_categories()
    start = page * PAGE_SIZE
    end = start + PAGE_SIZE
    items = categories[start:end]

    buttons = [
        [InlineKeyboardButton(f"• {item['label']}", callback_data=f"admin:view:{item['key']}")]
        for item in items
    ]

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️", callback_data=f"admin:page:{page - 1}"))
    if end < len(categories):
        nav_row.append(InlineKeyboardButton("➡️", callback_data=f"admin:page:{page + 1}"))
    if nav_row:
        buttons.append(nav_row)

    buttons.append([InlineKeyboardButton("➕ បន្ថែមថ្មី", callback_data="admin:add")])
    buttons.append([InlineKeyboardButton("🏠 ត្រឡប់ Admin Menu", callback_data="admin:home")])
    return InlineKeyboardMarkup(buttons)


def build_admin_view_keyboard(key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✏️ កែឈ្មោះ (label)", callback_data=f"admin:edit_label:{key}")],
            [InlineKeyboardButton("✏️ កែ System Prompt", callback_data=f"admin:edit_prompt:{key}")],
            [InlineKeyboardButton("🗑 លុប", callback_data=f"admin:delete:{key}")],
            [InlineKeyboardButton("⬅️ ត្រឡប់ទៅបញ្ជី", callback_data="admin:list")],
        ]
    )


def build_admin_delete_confirm_keyboard(key: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ បញ្ជាក់លុប", callback_data=f"admin:delete_confirm:{key}"),
                InlineKeyboardButton("❌ បោះបង់", callback_data=f"admin:delete_cancel:{key}"),
            ]
        ]
    )


# ─────────────────────────────────────────────────────────────
# Command Handlers
# ─────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    assert update.message is not None
    await update.message.reply_text(
        home_menu_text(),
        parse_mode=ParseMode.HTML,
        reply_markup=build_menu_keyboard(page=0),
    )


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    assert update.effective_user is not None and update.message is not None
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("អ្នកមិនមានសិទ្ធិចូលប្រើផ្ទាំងគ្រប់គ្រងនេះទេ។")
        return

    await update.message.reply_text(
        "🛠 <b>ផ្ទាំងគ្រប់គ្រង Admin</b>\n\nជ្រើសរើសសកម្មភាព៖",
        parse_mode=ParseMode.HTML,
        reply_markup=build_admin_home_keyboard(),
    )


# ─────────────────────────────────────────────────────────────
# Callback Query Handler (ពេលចុចប៊ូតុង)
# ─────────────────────────────────────────────────────────────

async def admin_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ដោះស្រាយប៊ូតុងទាំងអស់ដែល callback_data ចាប់ផ្ដើមដោយ 'admin:'។
    ត្រូវពិនិត្យ is_admin() ជានិច្ច — មិនមែនត្រឹមតែពេលចូល /admin ដំបូងទេ — ដើម្បីការពារ
    ករណីមានអ្នកប្រើផ្សេងចុចលើប៊ូតុង admin ដែលបាន forward/leak ។"""
    query = update.callback_query
    assert query is not None and query.data is not None and query.message is not None
    data = query.data
    user_id = query.from_user.id
    state_key: StateKey = (query.message.chat.id, _thread_id_of(query.message))

    if not is_admin(user_id):
        await query.edit_message_text("អ្នកមិនមានសិទ្ធិធ្វើសកម្មភាពនេះទេ។")
        return

    if data == "admin:home":
        admin_pending_action.pop(state_key, None)
        await query.edit_message_text(
            "🛠 <b>ផ្ទាំងគ្រប់គ្រង Admin</b>\n\nជ្រើសរើសសកម្មភាព៖",
            parse_mode=ParseMode.HTML,
            reply_markup=build_admin_home_keyboard(),
        )
        return

    if data == "admin:list" or data.startswith("admin:page:"):
        page = int(data.split(":")[-1]) if data.startswith("admin:page:") else 0
        await query.edit_message_text(
            "📋 <b>បញ្ជី Categories</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=build_admin_list_keyboard(page),
        )
        return

    if data == "admin:add":
        admin_pending_action[state_key] = {"action": "add_label"}
        await query.edit_message_text("សូមវាយបញ្ចូល ឈ្មោះ (label) សម្រាប់ category ថ្មី៖")
        return

    if data.startswith("admin:view:"):
        key = data.split(":", 2)[2]
        item = categories_store.find_category(key)
        if item is None:
            await query.edit_message_text(
                "រកមិនឃើញ category នេះទេ។", reply_markup=build_admin_list_keyboard()
            )
            return
        text = f"<b>{item['label']}</b>\n\nSystem prompt:\n{item['system_prompt']}"
        await query.edit_message_text(
            text, parse_mode=ParseMode.HTML, reply_markup=build_admin_view_keyboard(key)
        )
        return

    if data.startswith("admin:edit_label:"):
        key = data.split(":", 2)[2]
        admin_pending_action[state_key] = {"action": "edit_label", "key": key}
        await query.edit_message_text("សូមវាយបញ្ចូល ឈ្មោះ (label) ថ្មី៖")
        return

    if data.startswith("admin:edit_prompt:"):
        key = data.split(":", 2)[2]
        admin_pending_action[state_key] = {"action": "edit_prompt", "key": key}
        await query.edit_message_text("សូមវាយបញ្ចូល System prompt ថ្មី៖")
        return

    if data.startswith("admin:delete_confirm:"):
        key = data.split(":", 2)[2]
        categories_store.delete_category(key)
        await query.edit_message_text(
            "✅ បានលុបរួចរាល់។", reply_markup=build_admin_list_keyboard()
        )
        return

    if data.startswith("admin:delete_cancel:"):
        key = data.split(":", 2)[2]
        item = categories_store.find_category(key)
        if item is None:
            await query.edit_message_text(
                "រកមិនឃើញ category នេះទេ។", reply_markup=build_admin_list_keyboard()
            )
            return
        text = f"<b>{item['label']}</b>\n\nSystem prompt:\n{item['system_prompt']}"
        await query.edit_message_text(
            text, parse_mode=ParseMode.HTML, reply_markup=build_admin_view_keyboard(key)
        )
        return

    if data.startswith("admin:delete:"):
        key = data.split(":", 2)[2]
        item = categories_store.find_category(key)
        label = item["label"] if item else key
        await query.edit_message_text(
            f"តើអ្នកប្រាកដថាចង់លុប “{label}” មែនទេ?",
            reply_markup=build_admin_delete_confirm_keyboard(key),
        )
        return


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    assert query is not None and query.data is not None
    await query.answer()
    data = query.data

    if data.startswith("admin:"):
        await admin_button_handler(update, context)
        return

    assert query.message is not None
    state_key: StateKey = (query.message.chat.id, _thread_id_of(query.message))

    if data == "home":
        await query.edit_message_text(
            home_menu_text(), parse_mode=ParseMode.HTML, reply_markup=build_menu_keyboard(page=0)
        )
        return

    if data == "test:video_tool_revit":
        await query.edit_message_text(
            "🎬 <b>VIDEO TOOL REVIT</b>\n\n"
            "🚧 មុខងារនេះកំពុងសាកល្បង layout ប៉ុណ្ណោះ — មិនទាន់មានមុខងារពិតប្រាកដទេ។",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🏠 ត្រឡប់ទំព័រដើម", callback_data="home")]]
            ),
        )
        return

    if data.startswith("page:"):
        page = int(data.split(":", 1)[1])
        await query.edit_message_reply_markup(reply_markup=build_menu_keyboard(page=page))
        return

    if data.startswith("item:"):
        key = data.split(":", 1)[1]
        item = find_item(key)
        if item is None:
            await query.edit_message_text("សូមអភ័យទោស មិនអាចរកមុខងារនេះបានទេ។")
            return

        # ចងចាំថាសារបន្ទាប់ពីអ្នកប្រើប្រាស់ត្រូវផ្ញើទៅប្រភេទណា
        user_pending_prompt[state_key] = key

        await query.edit_message_text(
            f"📝 <b>{item['label']}</b>\n\n"
            "សូមវាយ ឬបិទភ្ជាប់ចម្ងល់ / ទិន្នន័យ / រូបមន្តរបស់អ្នកមកឲ្យខ្ញុំ "
            "ខ្ញុំនឹងជួយភ្លាមៗ។",
            parse_mode=ParseMode.HTML,
        )
        return


# ─────────────────────────────────────────────────────────────
# Message Handler (ពេលអ្នកប្រើប្រាស់វាយសារធម្មតា)
# ─────────────────────────────────────────────────────────────

async def handle_admin_pending_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """ដោះស្រាយសារ text ពេលអ្នកប្រើមាន admin_pending_action កំពុងរង់ចាំ។
    ត្រឡប់ True បើសារនេះត្រូវបានប្រើប្រាស់ (កុំឲ្យធ្លាក់ទៅ Claude flow ខាងក្រោម)។"""
    assert (
        update.effective_chat is not None
        and update.effective_user is not None
        and update.message is not None
        and update.message.text is not None
    )
    state_key: StateKey = (update.effective_chat.id, _thread_id_of(update.message))
    user_id = update.effective_user.id
    pending = admin_pending_action.get(state_key)
    if pending is None:
        return False

    if not is_admin(user_id):
        admin_pending_action.pop(state_key, None)
        await update.message.reply_text("អ្នកមិនមានសិទ្ធិធ្វើសកម្មភាពនេះទេ។")
        return True

    user_text = update.message.text
    action = pending["action"]

    if action == "add_label":
        admin_pending_action[state_key] = {"action": "add_prompt", "label": user_text}
        await update.message.reply_text("ល្អ! ឥឡូវសូមវាយបញ្ចូល System prompt សម្រាប់ category នេះ៖")
        return True

    if action == "add_prompt":
        label = pending["label"]
        new_item = categories_store.add_category(label, user_text)
        admin_pending_action.pop(state_key, None)
        await update.message.reply_text(
            f"✅ បានបន្ថែម category “{new_item['label']}” ដោយជោគជ័យ។\nសូមចុច /admin ដើម្បីបន្ត។"
        )
        return True

    if action == "edit_label":
        key = pending["key"]
        updated = categories_store.update_category(key, label=user_text)
        admin_pending_action.pop(state_key, None)
        if updated:
            await update.message.reply_text(
                f"✅ បានកែឈ្មោះទៅជា “{updated['label']}”។\nសូមចុច /admin ដើម្បីបន្ត។"
            )
        else:
            await update.message.reply_text("⚠️ រកមិនឃើញ category នេះទេ។")
        return True

    if action == "edit_prompt":
        key = pending["key"]
        updated = categories_store.update_category(key, system_prompt=user_text)
        admin_pending_action.pop(state_key, None)
        if updated:
            await update.message.reply_text(
                f"✅ បានកែ System prompt សម្រាប់ “{updated['label']}”។\nសូមចុច /admin ដើម្បីបន្ត។"
            )
        else:
            await update.message.reply_text("⚠️ រកមិនឃើញ category នេះទេ។")
        return True

    admin_pending_action.pop(state_key, None)
    return True


async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    assert (
        update.effective_chat is not None
        and update.message is not None
        and update.message.text is not None
    )
    state_key: StateKey = (update.effective_chat.id, _thread_id_of(update.message))
    user_text = update.message.text

    if await handle_admin_pending_message(update, context):
        return

    pending_key = user_pending_prompt.get(state_key)
    if pending_key is None:
        # ក្នុង Group/Topic កុំឆ្លើយតបរាល់សារធម្មតា — ចាំតែ private chat ទើបណែនាំ /start
        # ដើម្បីកុំឲ្យរំខានសមាជិកផ្សេងទៀតដែលកំពុងជជែកក្នុង topic ផ្សេង។
        if update.effective_chat.type == "private":
            await update.message.reply_text(
                "សូមចុច /start ដើម្បីបើកម៉ឺនុយជំនួយ Excel & Sheets។"
            )
        return

    item = find_item(pending_key)
    if item is None:
        await update.message.reply_text("សូមចុច /start ម្ដងទៀត។")
        return

    await update.message.chat.send_action(action="typing")
    answer = await ask_claude(item["system_prompt"], user_text)
    await update.message.reply_text(answer)

    # សម្អាតស្ថានភាព ដើម្បីអោយអ្នកប្រើប្រាស់ចុចម៉ឺនុយម្ដងទៀត
    user_pending_prompt.pop(state_key, None)
    await update.message.reply_text(
        "ចង់សួរបន្ថែមទៀត? ចុច /start ដើម្បីបើកម៉ឺនុយ។"
    )


# ─────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────

def main():
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("សូមកំណត់ TELEGRAM_BOT_TOKEN នៅក្នុងឯកសារ .env")
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("សូមកំណត់ ANTHROPIC_API_KEY នៅក្នុងឯកសារ .env")

    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    logger.info("Bot កំពុងដំណើរការ...")
    app.run_polling()


if __name__ == "__main__":
    main()
