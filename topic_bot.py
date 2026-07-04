"""
Telegram Bot — Forum Topics Assistant (K2-BIM ARCHVIZ style)
==============================================================
Bot នេះរចនាឡើងសម្រាប់ដំណើរការក្នុង **Supergroup ដែលបើក Topics (Forum Mode)**
ដូចជា Group "K2-BIM ARCHVIZ" ។ Bot តែមួយអាចមើលឃើញ និងឆ្លើយតបក្នុង Topic
ទាំងអស់ (SKETCHUP PLUGIN, D5 RENDER, LUMION, AUTOCAD, ENSCAPE, 3DMAX, REVIT ...)
ដោយផ្អែកលើ `message_thread_id` របស់ Topic នីមួយៗ។

លក្ខណៈពិសេស (Features):
    • ស្គាល់ automatically ថាសារមួយមកពី Topic ណា
    • អ្នកគ្រប់គ្រង (admin) អាចចុះឈ្មោះ (register) Topic ថ្មីៗ ដោយប្រើ command
      /register_topic ដោយផ្ញើក្នុង topic នោះផ្ទាល់ — Bot នឹងចងចាំ system prompt
      ដែលសមស្របតាមប្រធានបទ (ឧ. SketchUp, Lumion, Revit...)
    • ពេលមានគេសរសេរសារក្នុង topic ណាមួយ ហើយ **mention/reply ទៅ Bot** នោះ
      Bot នឹងឆ្លើយដោយប្រើ Claude API តាម system prompt ជាក់លាក់របស់ topic នោះ
    • ទិន្នន័យ topic ត្រូវបានរក្សាទុកក្នុងឯកសារ JSON (topics.json) ដើម្បីកុំ
      ឲ្យបាត់បង់ពេល restart bot

តម្រូវការ (Requirements):
    pip install -r requirements.txt

របៀបប្រើ (Setup):
    1. បង្កើត .env ដូចគំរូក្នុង .env.example (TELEGRAM_BOT_TOKEN, ANTHROPIC_API_KEY)
    2. បញ្ចូល Bot ទៅជា member របស់ Group ("K2-BIM ARCHVIZ")
    3. ដាក់ Bot ជា **Administrator** ជាមួយសិទ្ធិយ៉ាងតិច:
         - Manage Topics (ស្រេចចិត្ត តែណែនាំ)
         - Send Messages / Post in Topics
    4. រត់: python bot.py
    5. ចូលទៅ Topic នីមួយៗ (ឧ. SKETCHUP PLUGIN) ហើយវាយ:
         /register_topic SketchUp ជំនួយអំពី SketchUp plugin និងបញ្ហាបច្ចេកទេស
       Bot នឹងចងចាំថា topic នេះ (message_thread_id) ត្រូវឆ្លើយអំពី SketchUp
    6. បន្ទាប់មក អ្នកប្រើប្រាស់ណាម្នាក់អាច reply ឬ mention @BotUsername
       ក្នុង topic នោះ ដើម្បីសួរសំណួរ — Bot នឹងឆ្លើយស្វ័យប្រវត្តិ
"""

import os
import logging
from typing import Any
from dotenv import load_dotenv

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import anthropic

import topics_store

# ─────────────────────────────────────────────────────────────
# ការកំណត់ដំបូង (Setup)
# ─────────────────────────────────────────────────────────────
load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")

# អ្នកអាចដាក់ user_id របស់ admin ជាច្រើននាក់ ខណៈពេលចែកដោយសញ្ញា comma ក្នុង .env
# ឧ. ADMIN_IDS=123456789,987654321
ADMIN_IDS = {
    int(uid.strip())
    for uid in os.getenv("ADMIN_IDS", "").split(",")
    if uid.strip().isdigit()
}

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

DEFAULT_SYSTEM_PROMPT = (
    "អ្នកគឺជាជំនួយការជំនាញផ្នែក Architecture, BIM, និង 3D Visualization។ "
    "សូមឆ្លើយសំណួរអ្នកប្រើប្រាស់ដោយច្បាស់លាស់ ខ្លីៗ គោលបំណង និងជាភាសាខ្មែរ "
    "លុះត្រាតែអ្នកប្រើប្រាស់សរសេរជាភាសាផ្សេង។"
)

# ស្ថានភាព admin ដែលកំពុងវាយសារកែ topic ក្នុង private chat (user_id -> pending action)
admin_pending_action: dict[int, dict[str, Any]] = {}


# ─────────────────────────────────────────────────────────────
# មុខងារជំនួយ (Helpers)
# ─────────────────────────────────────────────────────────────

def is_admin(user_id: int) -> bool:
    # បើមិនបានកំណត់ ADMIN_IDS ទេ អនុញ្ញាតឲ្យអ្នកគ្រប់គ្រង group ណាមួយប្រើបាន
    # (ក្នុងឧទាហរណ៍នេះ យើងអនុញ្ញាតគ្រប់គ្នា បើ ADMIN_IDS ទទេ — កែតាមចង់បាន)
    if not ADMIN_IDS:
        return True
    return user_id in ADMIN_IDS


async def ask_claude(system_prompt: str, user_message: str) -> str:
    try:
        response = claude_client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        parts = [block.text for block in response.content if block.type == "text"]
        return "\n".join(parts) if parts else "សូមអភ័យទោស មិនមានចម្លើយត្រឡប់មកទេ។"
    except Exception as exc:  # noqa: BLE001
        logger.exception("Claude API error")
        return f"⚠️ មានបញ្ហាក្នុងការទាក់ទង AI៖ {exc}"


# ─────────────────────────────────────────────────────────────
# Command Handlers
# ─────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    assert update.message is not None
    await update.message.reply_text(
        "👋 ជំរាបសួរ! Bot នេះជួយឆ្លើយសំណួរតាមប្រធានបទ (Topic) ក្នុង Group នេះ។\n\n"
        "អ្នកគ្រប់គ្រងអាចប្រើ /register_topic ដើម្បីចុះឈ្មោះ topic។\n"
        "សមាជិកអាច reply ឬ mention Bot ក្នុង topic ណាមួយដើម្បីសួរសំណួរ។"
    )


async def register_topic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    user = update.effective_user
    chat = update.effective_chat
    assert message is not None and user is not None and chat is not None

    if chat.type not in (ChatType.SUPERGROUP, ChatType.GROUP):
        await message.reply_text("Command នេះប្រើបានតែក្នុង Group/Topic ប៉ុណ្ណោះ។")
        return

    if not is_admin(user.id):
        await message.reply_text("🚫 មានតែអ្នកគ្រប់គ្រង (admin) ប៉ុណ្ណោះទើបអាចប្រើ command នេះបាន។")
        return

    if not context.args:
        await message.reply_text(
            "សូមប្រើទម្រង់៖\n"
            "/register_topic <ឈ្មោះ> <ការណែនាំ system prompt (ស្រេចចិត្ត)>\n\n"
            "ឧទាហរណ៍៖\n"
            "/register_topic SketchUp ជំនួយអំពី SketchUp plugin និងបញ្ហាបច្ចេកទេស"
        )
        return

    topic_name = context.args[0]
    extra_instruction = " ".join(context.args[1:]).strip()

    system_prompt = DEFAULT_SYSTEM_PROMPT
    if extra_instruction:
        system_prompt = (
            f"អ្នកគឺជាអ្នកជំនាញផ្នែក {topic_name}។ {extra_instruction}\n"
            "សូមឆ្លើយឲ្យច្បាស់លាស់ ខ្លីៗ និងអាចអនុវត្តបានជាក់ស្តែង។"
        )

    thread_id = message.message_thread_id  # None បើសារនេះមិននៅក្នុង topic ណាមួយ
    topics_store.set_topic_config(chat.id, thread_id, topic_name, system_prompt)

    await message.reply_text(
        f"✅ បានចុះឈ្មោះ topic នេះថា « {topic_name} » រួចរាល់!\n"
        "ឥឡូវនេះសមាជិកអាច reply/mention Bot ក្នុង topic នេះដើម្បីសួរសំណួរ។"
    )


async def list_topics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    chat = update.effective_chat
    assert message is not None and chat is not None

    chat_key = str(chat.id)
    chat_topics = topics_store.load_topics().get(chat_key, {})

    if not chat_topics:
        await message.reply_text("មិនទាន់មាន topic ណាមួយត្រូវបានចុះឈ្មោះនៅឡើយទេ។")
        return

    lines = ["📋 <b>បញ្ជី Topic ដែលបានចុះឈ្មោះ</b>:"]
    for thread_id, info in chat_topics.items():
        lines.append(f"• {info['name']}  (thread_id: {thread_id})")

    await message.reply_text("\n".join(lines), parse_mode="HTML")


async def unregister_topic(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    user = update.effective_user
    chat = update.effective_chat
    assert message is not None and user is not None and chat is not None

    if not is_admin(user.id):
        await message.reply_text("🚫 មានតែអ្នកគ្រប់គ្រង (admin) ប៉ុណ្ណោះទើបអាចប្រើ command នេះបាន។")
        return

    chat_key = str(chat.id)
    thread_key = str(message.message_thread_id) if message.message_thread_id else "0"

    existing = topics_store.load_topics().get(chat_key, {}).get(thread_key)
    if existing is not None and topics_store.delete_topic(chat_key, thread_key):
        await message.reply_text(f"🗑️ បានលុប topic « {existing['name']} » ចេញរួចរាល់។")
    else:
        await message.reply_text("Topic នេះមិនទាន់បានចុះឈ្មោះទេ។")


# ─────────────────────────────────────────────────────────────
# Admin Panel — គ្រប់គ្រង Topic ទាំងអស់ពី Private Chat
# ─────────────────────────────────────────────────────────────

async def build_admin_topics_keyboard(bot: Bot) -> InlineKeyboardMarkup:
    """បង្កើត keyboard បញ្ជី topic ទាំងអស់ (រួមគ្រប់ Group) សម្រាប់ផ្ទាំង admin"""
    buttons: list[list[InlineKeyboardButton]] = []
    for chat_key, threads in topics_store.load_topics().items():
        try:
            chat = await bot.get_chat(int(chat_key))
            chat_title = chat.title or chat_key
        except Exception:  # noqa: BLE001
            chat_title = chat_key
        for thread_key, info in threads.items():
            buttons.append(
                [
                    InlineKeyboardButton(
                        f"• {chat_title} › {info['name']}",
                        callback_data=f"adm:view:{chat_key}:{thread_key}",
                    )
                ]
            )

    if not buttons:
        buttons.append(
            [InlineKeyboardButton("(មិនទាន់មាន topic ណាមួយត្រូវបានចុះឈ្មោះទេ)", callback_data="adm:noop")]
        )
    return InlineKeyboardMarkup(buttons)


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    user = update.effective_user
    chat = update.effective_chat
    assert message is not None and user is not None and chat is not None

    if chat.type != ChatType.PRIVATE:
        await message.reply_text("សូមផ្ញើ /admin ក្នុង private chat ជាមួយ Bot ដើម្បីគ្រប់គ្រង Topic ទាំងអស់ពី 1 កន្លែង។")
        return

    if not is_admin(user.id):
        await message.reply_text("អ្នកមិនមានសិទ្ធិចូលប្រើផ្ទាំងគ្រប់គ្រងនេះទេ។")
        return

    admin_pending_action.pop(user.id, None)
    keyboard = await build_admin_topics_keyboard(context.bot)
    await message.reply_text(
        "🛠 <b>គ្រប់គ្រង Topic ទាំងអស់</b>\n\nជ្រើសរើស topic ដើម្បីមើល / កែ / លុប៖",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def admin_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    assert query is not None and query.data is not None and query.from_user is not None
    data = query.data
    user_id = query.from_user.id

    if not is_admin(user_id):
        await query.answer("អ្នកមិនមានសិទ្ធិធ្វើសកម្មភាពនេះទេ។", show_alert=True)
        return
    await query.answer()

    if data == "adm:noop":
        return

    if data == "adm:home":
        admin_pending_action.pop(user_id, None)
        keyboard = await build_admin_topics_keyboard(context.bot)
        await query.edit_message_text(
            "🛠 <b>គ្រប់គ្រង Topic ទាំងអស់</b>\n\nជ្រើសរើស topic ដើម្បីមើល / កែ / លុប៖",
            parse_mode="HTML",
            reply_markup=keyboard,
        )
        return

    if data.startswith("adm:view:"):
        _, _, chat_key, thread_key = data.split(":", 3)
        info = topics_store.load_topics().get(chat_key, {}).get(thread_key)
        if info is None:
            await query.edit_message_text("Topic នេះលែងមានទៀតហើយ។")
            return
        text = f"<b>{info['name']}</b>\n\nSystem prompt:\n{info['system_prompt']}"
        keyboard = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("✏️ កែឈ្មោះ", callback_data=f"adm:edit_name:{chat_key}:{thread_key}")],
                [InlineKeyboardButton("✏️ កែ System Prompt", callback_data=f"adm:edit_prompt:{chat_key}:{thread_key}")],
                [InlineKeyboardButton("🗑 លុប", callback_data=f"adm:delete:{chat_key}:{thread_key}")],
                [InlineKeyboardButton("⬅️ ត្រឡប់ទៅបញ្ជី", callback_data="adm:home")],
            ]
        )
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)
        return

    if data.startswith("adm:edit_name:"):
        _, _, chat_key, thread_key = data.split(":", 3)
        admin_pending_action[user_id] = {"action": "edit_name", "chat_key": chat_key, "thread_key": thread_key}
        await query.edit_message_text("សូមវាយបញ្ចូល ឈ្មោះ topic ថ្មី៖")
        return

    if data.startswith("adm:edit_prompt:"):
        _, _, chat_key, thread_key = data.split(":", 3)
        admin_pending_action[user_id] = {"action": "edit_prompt", "chat_key": chat_key, "thread_key": thread_key}
        await query.edit_message_text("សូមវាយបញ្ចូល System prompt ថ្មី៖")
        return

    if data.startswith("adm:delete_confirm:"):
        _, _, chat_key, thread_key = data.split(":", 3)
        topics_store.delete_topic(chat_key, thread_key)
        keyboard = await build_admin_topics_keyboard(context.bot)
        await query.edit_message_text(
            "✅ បានលុបរួចរាល់។\n\n🛠 <b>គ្រប់គ្រង Topic ទាំងអស់</b>",
            parse_mode="HTML",
            reply_markup=keyboard,
        )
        return

    if data.startswith("adm:delete:"):
        _, _, chat_key, thread_key = data.split(":", 3)
        info = topics_store.load_topics().get(chat_key, {}).get(thread_key)
        label = info["name"] if info else thread_key
        keyboard = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("✅ បញ្ជាក់លុប", callback_data=f"adm:delete_confirm:{chat_key}:{thread_key}"),
                    InlineKeyboardButton("❌ បោះបង់", callback_data=f"adm:view:{chat_key}:{thread_key}"),
                ]
            ]
        )
        await query.edit_message_text(f"តើអ្នកប្រាកដថាចង់លុប « {label} » មែនទេ?", reply_markup=keyboard)
        return


async def handle_admin_pending_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """ដោះស្រាយសារ text ក្នុង private chat ពេល admin កំពុងកែ topic (name/system_prompt)។
    ត្រឡប់ True បើសារនេះត្រូវបានប្រើប្រាស់ (កុំឲ្យធ្លាក់ទៅ Claude flow ធម្មតា)។"""
    message = update.message
    user = update.effective_user
    assert message is not None and message.text is not None and user is not None

    pending = admin_pending_action.get(user.id)
    if pending is None:
        return False

    if not is_admin(user.id):
        admin_pending_action.pop(user.id, None)
        return False

    chat_key = pending["chat_key"]
    thread_key = pending["thread_key"]
    action = pending["action"]
    data = topics_store.load_topics()
    info = data.get(chat_key, {}).get(thread_key)
    if info is None:
        admin_pending_action.pop(user.id, None)
        await message.reply_text("⚠️ Topic នេះលែងមានទៀតហើយ។")
        return True

    if action == "edit_name":
        info["name"] = message.text.strip()
        topics_store.save_topics(data)
        admin_pending_action.pop(user.id, None)
        await message.reply_text(f"✅ បានកែឈ្មោះទៅជា « {info['name']} »។\nសូមចុច /admin ដើម្បីបន្ត។")
        return True

    if action == "edit_prompt":
        info["system_prompt"] = message.text.strip()
        topics_store.save_topics(data)
        admin_pending_action.pop(user.id, None)
        await message.reply_text(f"✅ បានកែ System prompt សម្រាប់ « {info['name']} »។\nសូមចុច /admin ដើម្បីបន្ត។")
        return True

    admin_pending_action.pop(user.id, None)
    return True


# ─────────────────────────────────────────────────────────────
# Message Handler — ឆ្លើយតបតាម Topic
# ─────────────────────────────────────────────────────────────

async def topic_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    chat = update.effective_chat
    if message is None or message.text is None or chat is None:
        return

    if chat.type == ChatType.PRIVATE and await handle_admin_pending_message(update, context):
        return

    bot_username = context.bot.username  # e.g. "Sopheaktra_helper_bot"

    is_reply_to_bot = (
        message.reply_to_message is not None
        and message.reply_to_message.from_user is not None
        and message.reply_to_message.from_user.id == context.bot.id
    )
    is_mentioned = bot_username is not None and f"@{bot_username}" in message.text

    # ក្នុង private chat ឆ្លើយគ្រប់សារ; ក្នុង group ឆ្លើយតែពេល reply/mention ប៉ុណ្ណោះ
    # ដើម្បីជៀសវាងការរំខានក្នុងការសន្ទនាធម្មតារបស់សមាជិក
    if chat.type != ChatType.PRIVATE and not (is_reply_to_bot or is_mentioned):
        return

    thread_id = message.message_thread_id
    topic_config = topics_store.get_topic_config(chat.id, thread_id)
    system_prompt = topic_config["system_prompt"] if topic_config else DEFAULT_SYSTEM_PROMPT

    # ដក mention ចេញពីអត្ថបទសួរ
    user_text = message.text.replace(f"@{bot_username}", "").strip() if bot_username else message.text

    await message.chat.send_action(action="typing")
    answer = await ask_claude(system_prompt, user_text)

    await message.reply_text(answer, message_thread_id=thread_id)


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
    app.add_handler(CommandHandler("register_topic", register_topic))
    app.add_handler(CommandHandler("list_topics", list_topics))
    app.add_handler(CommandHandler("unregister_topic", unregister_topic))
    app.add_handler(CallbackQueryHandler(admin_panel_callback, pattern=r"^adm:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, topic_message_handler))

    logger.info("Bot កំពុងដំណើរការ...")
    app.run_polling()


if __name__ == "__main__":
    main()
