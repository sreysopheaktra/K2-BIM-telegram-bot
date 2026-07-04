"""
Shared JSON-backed storage for Web Admin Form users
====================================================
ប្រើដោយ admin_web.py សម្រាប់គ្រប់គ្រង admin account (username + password)
សម្រាប់ចូលប្រើ Web Admin Form។ ទិន្នន័យរក្សាទុកជា admin_users.json
នៅក្នុងថតដដែលនឹងឯកសារនេះ។ Password រក្សាទុកជា hash (មិនមែនអត្ថបទធម្មតា)។
"""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

DATA_FILE = Path(__file__).parent / "admin_users.json"


def load_users() -> list[dict[str, Any]]:
    if not DATA_FILE.exists():
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_users(users: list[dict[str, Any]]) -> None:
    fd, tmp_path = tempfile.mkstemp(
        dir=DATA_FILE.parent, prefix=".admin_users_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(users, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, DATA_FILE)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def find_user(username: str) -> dict[str, Any] | None:
    for u in load_users():
        if u["username"] == username:
            return u
    return None


def verify_password(username: str, password: str) -> bool:
    user = find_user(username)
    if user is None:
        return False
    return check_password_hash(user["password_hash"], password)


def add_user(username: str, password: str) -> dict[str, Any]:
    users = load_users()
    if any(u["username"] == username for u in users):
        raise ValueError("Username មានរួចហើយ")
    new_user = {"username": username, "password_hash": generate_password_hash(password)}
    users.append(new_user)
    save_users(users)
    return new_user


def update_password(username: str, password: str) -> bool:
    users = load_users()
    for u in users:
        if u["username"] == username:
            u["password_hash"] = generate_password_hash(password)
            save_users(users)
            return True
    return False


def delete_user(username: str) -> bool:
    users = load_users()
    remaining = [u for u in users if u["username"] != username]
    if len(remaining) == len(users):
        return False
    save_users(remaining)
    return True


def ensure_seed_user(username: str, password: str) -> None:
    """បើមិនទាន់មាន admin ណាមួយសោះ បង្កើត admin ដំបូងពី .env (bootstrap លើកទីមួយ)"""
    if not username or not password:
        return
    if not load_users():
        add_user(username, password)
