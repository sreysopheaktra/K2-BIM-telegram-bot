"""
Web Admin Form — គ្រប់គ្រង Category / System Prompt តាមរយៈ Browser
======================================================================
ប្រើ categories_store.py ដូចគ្នានឹង bot.py ដើម្បីធានាថា categories.json
មានទម្រង់ត្រឹមត្រូវជានិច្ច (key / label / system_prompt) និងផ្លាស់ប្តូរឃើញភ្លាមៗ
ដោយមិនចាំបាច់ restart bot.py ទេ។

Setup:
    pip install -r admin_web_requirements.txt
    ចម្លង admin_web.env.example ទៅ .env ហើយបំពេញ ADMIN_WEB_USERNAME / ADMIN_WEB_PASSWORD
    (ប្រើតែលើកទីមួយ ដើម្បីបង្កើត admin ដំបូង — admin ក្រោយៗអាចបន្ថែមតាមរយៈទំព័រ "គ្រប់គ្រង Admin")
    python admin_web.py
    បើកកម្មវិធីរុករក (browser) ទៅ http://127.0.0.1:5000
"""

import os
import secrets
from functools import wraps
from typing import Callable, ParamSpec

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template_string, request, session, url_for
from flask.typing import ResponseReturnValue

import categories_store
import topics_store
import users_store

load_dotenv()

SECRET_KEY = os.getenv("ADMIN_WEB_SECRET_KEY") or secrets.token_hex(32)

app = Flask(__name__)
app.secret_key = SECRET_KEY

users_store.ensure_seed_user(
    os.getenv("ADMIN_WEB_USERNAME", "admin"), os.getenv("ADMIN_WEB_PASSWORD", "")
)


# ─────────────────────────────────────────────────────────────
# Auth
# ─────────────────────────────────────────────────────────────

P = ParamSpec("P")


def login_required(view: Callable[P, ResponseReturnValue]) -> Callable[P, ResponseReturnValue]:
    @wraps(view)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> ResponseReturnValue:
        username = session.get("username")
        if not username or users_store.find_user(username) is None:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


LOGIN_PAGE = """
<!doctype html>
<html lang="km"><head><meta charset="utf-8">
<title>ចូលប្រព័ន្ធ — Admin</title>
{{ style|safe }}
</head><body>
<div class="wrap">
  <h1>🔐 ចូលប្រព័ន្ធ Admin</h1>
  {% with messages = get_flashed_messages() %}
    {% if messages %}<div class="flash">{{ messages[0] }}</div>{% endif %}
  {% endwith %}
  <form method="post">
    <label>Username</label>
    <input type="text" name="username" autofocus required>
    <label>Password</label>
    <input type="password" name="password" required>
    <button type="submit">ចូល</button>
  </form>
</div>
</body></html>
"""


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if users_store.verify_password(username, password):
            session["username"] = username
            return redirect(request.args.get("next") or url_for("index"))
        flash("Username ឬ Password មិនត្រឹមត្រូវ។")
    return render_template_string(LOGIN_PAGE, style=STYLE)


@app.route("/logout")
def logout():
    session.pop("username", None)
    return redirect(url_for("login"))


# ─────────────────────────────────────────────────────────────
# Shared style
# ─────────────────────────────────────────────────────────────

STYLE = """
<style>
  :root { color-scheme: light dark; }
  body { font-family: "Khmer OS", "Noto Sans Khmer", system-ui, sans-serif;
         max-width: 720px; margin: 40px auto; padding: 0 16px; }
  .wrap { border: 1px solid #8884; border-radius: 12px; padding: 24px; }
  h1 { font-size: 1.3rem; margin-top: 0; }
  label { display: block; margin: 12px 0 4px; font-weight: 600; }
  input[type=text], textarea, input[type=password] {
    width: 100%; box-sizing: border-box; padding: 8px; border-radius: 8px;
    border: 1px solid #8886; font-size: 1rem; font-family: inherit;
  }
  textarea { min-height: 140px; resize: vertical; }
  button { margin-top: 16px; padding: 8px 18px; border-radius: 8px; border: none;
           background: #2563eb; color: #fff; font-size: 1rem; cursor: pointer; }
  button.danger { background: #dc2626; }
  button.secondary { background: #6b7280; }
  .flash { background: #fef3c7; border: 1px solid #f59e0b; border-radius: 8px;
           padding: 8px 12px; margin-bottom: 12px; }
  .cat { border: 1px solid #8884; border-radius: 10px; padding: 14px; margin-bottom: 12px; }
  .cat h3 { margin: 0 0 6px; }
  .cat p { margin: 0 0 10px; opacity: .8; white-space: pre-wrap; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; }
  .row form { margin: 0; }
  a.btn { display: inline-block; padding: 6px 14px; border-radius: 8px; background: #2563eb;
          color: #fff; text-decoration: none; font-size: .9rem; }
  .topbar { display: flex; justify-content: space-between; align-items: center; }
  .topbar a { font-size: .85rem; }
  .topbar .links { display: flex; gap: 14px; }
  .user { border: 1px solid #8884; border-radius: 10px; padding: 12px 14px;
          margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
</style>
"""

LIST_PAGE = """
<!doctype html>
<html lang="km"><head><meta charset="utf-8">
<title>Category Admin</title>
{{ style|safe }}
</head><body>
<div class="wrap">
  <div class="topbar">
    <h1>📋 គ្រប់គ្រង Category</h1>
    <div class="links">
      <a href="{{ url_for('topics_page') }}">🗂 គ្រប់គ្រង Topics</a>
      <a href="{{ url_for('users_page') }}">👤 គ្រប់គ្រង Admin</a>
      <a href="{{ url_for('logout') }}">ចាកចេញ</a>
    </div>
  </div>
  {% with messages = get_flashed_messages() %}
    {% if messages %}<div class="flash">{{ messages[0] }}</div>{% endif %}
  {% endwith %}

  {% for c in categories %}
  <div class="cat">
    <h3>{{ c.label }}</h3>
    <p>{{ c.system_prompt[:200] }}{% if c.system_prompt|length > 200 %}...{% endif %}</p>
    <div class="row">
      <a class="btn" href="{{ url_for('edit_category', key=c.key) }}">📝 កែប្រែ</a>
      <form method="post" action="{{ url_for('delete_category', key=c.key) }}"
            onsubmit="return confirm('តើប្រាកដថាចង់លុប «{{ c.label }}» ឬទេ?');">
        <button type="submit" class="danger">🗑️ លុប</button>
      </form>
    </div>
  </div>
  {% else %}
  <p>មិនទាន់មាន category ណាមួយទេ។</p>
  {% endfor %}

  <a class="btn" href="{{ url_for('new_category') }}">➕ បន្ថែម Category ថ្មី</a>
</div>
</body></html>
"""

FORM_PAGE = """
<!doctype html>
<html lang="km"><head><meta charset="utf-8">
<title>{{ title }}</title>
{{ style|safe }}
</head><body>
<div class="wrap">
  <div class="topbar">
    <h1>{{ title }}</h1>
    <div class="links">
      <a href="{{ url_for('topics_page') }}">🗂 គ្រប់គ្រង Topics</a>
      <a href="{{ url_for('users_page') }}">👤 គ្រប់គ្រង Admin</a>
      <a href="{{ url_for('logout') }}">ចាកចេញ</a>
    </div>
  </div>
  {% with messages = get_flashed_messages() %}
    {% if messages %}<div class="flash">{{ messages[0] }}</div>{% endif %}
  {% endwith %}
  <form method="post">
    <label>ឈ្មោះ Category</label>
    <input type="text" name="label" value="{{ label or '' }}" required>

    <label>System Prompt</label>
    <textarea name="system_prompt" required>{{ system_prompt or '' }}</textarea>

    <div class="row">
      <button type="submit">💾 រក្សាទុក</button>
      <a class="btn secondary" href="{{ url_for('index') }}">បោះបង់</a>
    </div>
  </form>
</div>
</body></html>
"""

USERS_PAGE = """
<!doctype html>
<html lang="km"><head><meta charset="utf-8">
<title>គ្រប់គ្រង Admin</title>
{{ style|safe }}
</head><body>
<div class="wrap">
  <div class="topbar">
    <h1>👤 គ្រប់គ្រង Admin</h1>
    <div class="links">
      <a href="{{ url_for('topics_page') }}">🗂 គ្រប់គ្រង Topics</a>
      <a href="{{ url_for('index') }}">⬅️ ត្រឡប់ទៅ Category</a>
      <a href="{{ url_for('logout') }}">ចាកចេញ</a>
    </div>
  </div>
  {% with messages = get_flashed_messages() %}
    {% if messages %}<div class="flash">{{ messages[0] }}</div>{% endif %}
  {% endwith %}

  {% for u in users %}
  <div class="user">
    <span>{{ u.username }}{% if u.username == current_user %} (អ្នក){% endif %}</span>
    {% if users|length > 1 %}
    <form method="post" action="{{ url_for('delete_user_route', username=u.username) }}"
          onsubmit="return confirm('តើប្រាកដថាចង់លុប admin «{{ u.username }}» ឬទេ?');">
      <button type="submit" class="danger">🗑️ លុប</button>
    </form>
    {% endif %}
  </div>
  {% endfor %}

  <h1 style="margin-top:24px;">➕ បន្ថែម Admin ថ្មី</h1>
  <form method="post" action="{{ url_for('new_user_route') }}">
    <label>Username</label>
    <input type="text" name="username" required>
    <label>Password</label>
    <input type="password" name="password" required>
    <button type="submit">💾 បន្ថែម</button>
  </form>
</div>
</body></html>
"""

TOPICS_PAGE = """
<!doctype html>
<html lang="km"><head><meta charset="utf-8">
<title>គ្រប់គ្រង Topics</title>
{{ style|safe }}
</head><body>
<div class="wrap">
  <div class="topbar">
    <h1>🗂 គ្រប់គ្រង Topics</h1>
    <div class="links">
      <a href="{{ url_for('index') }}">⬅️ ត្រឡប់ទៅ Category</a>
      <a href="{{ url_for('logout') }}">ចាកចេញ</a>
    </div>
  </div>
  <p style="opacity:.75; margin-top:-6px;">
    Topic ថ្មីត្រូវចុះឈ្មោះជាមុនតាមរយៈ command <code>/register_topic</code> ក្នុង Telegram —
    ទំព័រនេះប្រើសម្រាប់កែ ឬលុប Topic ដែលបានចុះឈ្មោះរួច។
  </p>
  {% with messages = get_flashed_messages() %}
    {% if messages %}<div class="flash">{{ messages[0] }}</div>{% endif %}
  {% endwith %}

  {% for t in topics %}
  <div class="cat">
    <h3>{{ t.name }}</h3>
    <p>Chat: {{ t.chat_key }} · Thread: {{ t.thread_key }}</p>
    <p>{{ t.system_prompt[:200] }}{% if t.system_prompt|length > 200 %}...{% endif %}</p>
    <div class="row">
      <a class="btn" href="{{ url_for('edit_topic_route', chat_key=t.chat_key, thread_key=t.thread_key) }}">📝 កែប្រែ</a>
      <form method="post" action="{{ url_for('delete_topic_route', chat_key=t.chat_key, thread_key=t.thread_key) }}"
            onsubmit="return confirm('តើប្រាកដថាចង់លុប topic «{{ t.name }}» ឬទេ?');">
        <button type="submit" class="danger">🗑️ លុប</button>
      </form>
    </div>
  </div>
  {% else %}
  <p>មិនទាន់មាន topic ណាមួយត្រូវបានចុះឈ្មោះទេ។</p>
  {% endfor %}
</div>
</body></html>
"""

TOPIC_FORM_PAGE = """
<!doctype html>
<html lang="km"><head><meta charset="utf-8">
<title>{{ title }}</title>
{{ style|safe }}
</head><body>
<div class="wrap">
  <div class="topbar">
    <h1>{{ title }}</h1>
    <div class="links">
      <a href="{{ url_for('topics_page') }}">⬅️ ត្រឡប់ទៅ Topics</a>
      <a href="{{ url_for('logout') }}">ចាកចេញ</a>
    </div>
  </div>
  {% with messages = get_flashed_messages() %}
    {% if messages %}<div class="flash">{{ messages[0] }}</div>{% endif %}
  {% endwith %}
  <form method="post">
    <label>ឈ្មោះ Topic</label>
    <input type="text" name="name" value="{{ name or '' }}" required>

    <label>System Prompt</label>
    <textarea name="system_prompt" required>{{ system_prompt or '' }}</textarea>

    <div class="row">
      <button type="submit">💾 រក្សាទុក</button>
      <a class="btn secondary" href="{{ url_for('topics_page') }}">បោះបង់</a>
    </div>
  </form>
</div>
</body></html>
"""


# ─────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────

@app.route("/")
@login_required
def index():
    categories = categories_store.load_categories()
    return render_template_string(LIST_PAGE, categories=categories, style=STYLE)


@app.route("/category/new", methods=["GET", "POST"])
@login_required
def new_category():
    if request.method == "POST":
        label = request.form.get("label", "").strip()
        system_prompt = request.form.get("system_prompt", "").strip()
        if not label or not system_prompt:
            flash("សូមបំពេញទាំងឈ្មោះ និង System Prompt។")
            return render_template_string(
                FORM_PAGE, title="➕ Category ថ្មី", label=label,
                system_prompt=system_prompt, style=STYLE,
            )
        categories_store.add_category(label, system_prompt)
        flash(f"បានបន្ថែម « {label} » រួចរាល់!")
        return redirect(url_for("index"))
    return render_template_string(FORM_PAGE, title="➕ Category ថ្មី", style=STYLE)


@app.route("/category/<key>/edit", methods=["GET", "POST"])
@login_required
def edit_category(key: str):
    item = categories_store.find_category(key)
    if item is None:
        flash("Category នេះមិនមានទៀតទេ។")
        return redirect(url_for("index"))

    if request.method == "POST":
        label = request.form.get("label", "").strip()
        system_prompt = request.form.get("system_prompt", "").strip()
        if not label or not system_prompt:
            flash("សូមបំពេញទាំងឈ្មោះ និង System Prompt។")
            return render_template_string(
                FORM_PAGE, title=f"📝 កែប្រែ « {item['label']} »", label=label,
                system_prompt=system_prompt, style=STYLE,
            )
        categories_store.update_category(key, label=label, system_prompt=system_prompt)
        flash(f"បានធ្វើបច្ចុប្បន្នភាព « {label} » រួចរាល់!")
        return redirect(url_for("index"))

    return render_template_string(
        FORM_PAGE, title=f"📝 កែប្រែ « {item['label']} »",
        label=item["label"], system_prompt=item["system_prompt"], style=STYLE,
    )


@app.route("/category/<key>/delete", methods=["POST"])
@login_required
def delete_category(key: str):
    item = categories_store.find_category(key)
    if categories_store.delete_category(key):
        flash(f"បានលុប « {item['label']} » រួចរាល់!" if item else "បានលុបរួចរាល់!")
    else:
        flash("Category នេះមិនមានទៀតទេ។")
    return redirect(url_for("index"))


@app.route("/users")
@login_required
def users_page():
    users = users_store.load_users()
    return render_template_string(
        USERS_PAGE, users=users, current_user=session.get("username"), style=STYLE
    )


@app.route("/users/new", methods=["POST"])
@login_required
def new_user_route():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not username or not password:
        flash("សូមបំពេញទាំង Username និង Password។")
    else:
        try:
            users_store.add_user(username, password)
            flash(f"បានបន្ថែម admin « {username} » រួចរាល់!")
        except ValueError as e:
            flash(str(e))
    return redirect(url_for("users_page"))


@app.route("/users/<username>/delete", methods=["POST"])
@login_required
def delete_user_route(username: str):
    if len(users_store.load_users()) <= 1:
        flash("មិនអាចលុប admin ចុងក្រោយបានទេ។")
    elif users_store.delete_user(username):
        flash(f"បានលុប admin « {username} » រួចរាល់!")
        if username == session.get("username"):
            session.pop("username", None)
            return redirect(url_for("login"))
    else:
        flash("Admin នេះមិនមានទៀតទេ។")
    return redirect(url_for("users_page"))


@app.route("/topics")
@login_required
def topics_page():
    topics = topics_store.list_all_topics()
    return render_template_string(TOPICS_PAGE, topics=topics, style=STYLE)


@app.route("/topics/<chat_key>/<thread_key>/edit", methods=["GET", "POST"])
@login_required
def edit_topic_route(chat_key: str, thread_key: str):
    info = topics_store.load_topics().get(chat_key, {}).get(thread_key)
    if info is None:
        flash("Topic នេះមិនមានទៀតទេ។")
        return redirect(url_for("topics_page"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        system_prompt = request.form.get("system_prompt", "").strip()
        if not name or not system_prompt:
            flash("សូមបំពេញទាំងឈ្មោះ និង System Prompt។")
            return render_template_string(
                TOPIC_FORM_PAGE, title=f"📝 កែប្រែ « {info['name']} »", name=name,
                system_prompt=system_prompt, style=STYLE,
            )
        topics_store.set_topic_config(int(chat_key), int(thread_key), name, system_prompt)
        flash(f"បានធ្វើបច្ចុប្បន្នភាព « {name} » រួចរាល់!")
        return redirect(url_for("topics_page"))

    return render_template_string(
        TOPIC_FORM_PAGE, title=f"📝 កែប្រែ « {info['name']} »",
        name=info["name"], system_prompt=info["system_prompt"], style=STYLE,
    )


@app.route("/topics/<chat_key>/<thread_key>/delete", methods=["POST"])
@login_required
def delete_topic_route(chat_key: str, thread_key: str):
    info = topics_store.load_topics().get(chat_key, {}).get(thread_key)
    if topics_store.delete_topic(chat_key, thread_key):
        flash(f"បានលុប topic « {info['name']} » រួចរាល់!" if info else "បានលុបរួចរាល់!")
    else:
        flash("Topic នេះមិនមានទៀតទេ។")
    return redirect(url_for("topics_page"))


if __name__ == "__main__":
    if not users_store.load_users():
        print(
            "⚠️  មិនទាន់មាន admin ណាមួយទេ — សូមកំណត់ ADMIN_WEB_USERNAME "
            "និង ADMIN_WEB_PASSWORD ក្នុង .env រួចដំណើរការម្តងទៀត។"
        )
    port = int(os.getenv("ADMIN_WEB_PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
