"""
Shared JSON-backed storage for Forum Topic registry
=====================================================
ប្រើដោយ topic_bot.py (ដើម្បីឆ្លើយតបតាម Topic) និង admin_web.py
(ដើម្បីគ្រប់គ្រង Topic តាមរយៈ Browser)។ ទិន្នន័យរក្សាទុកជា topics.json
នៅក្នុងថតដដែលនឹងឯកសារនេះ។ គ្មាន cache ក្នុង memory ទេ — គ្រប់ការហៅ
load_topics() អានឯកសារឡើងវិញ ដើម្បីឲ្យការផ្លាស់ប្តូរលេចឡើងភ្លាមៗ
ដោយមិនចាំបាច់ restart bot។

រចនាសម្ព័ន្ធ topics.json:
{
  "<chat_id>": {
      "<message_thread_id>": {"name": "SketchUp", "system_prompt": "..."},
      ...
  },
  ...
}
"""

import json
from pathlib import Path
from typing import TypedDict

DATA_FILE = Path(__file__).parent / "topics.json"


class TopicConfig(TypedDict):
    name: str
    system_prompt: str


TopicsData = dict[str, dict[str, TopicConfig]]


def load_topics() -> TopicsData:
    if not DATA_FILE.exists():
        return {}
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_topics(data: TopicsData) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_topic_config(chat_id: int, thread_id: int | None) -> TopicConfig | None:
    chat_key = str(chat_id)
    thread_key = str(thread_id) if thread_id is not None else "0"
    return load_topics().get(chat_key, {}).get(thread_key)


def set_topic_config(chat_id: int, thread_id: int | None, name: str, system_prompt: str) -> None:
    chat_key = str(chat_id)
    thread_key = str(thread_id) if thread_id is not None else "0"
    data = load_topics()
    data.setdefault(chat_key, {})[thread_key] = TopicConfig(name=name, system_prompt=system_prompt)
    save_topics(data)


def delete_topic(chat_key: str, thread_key: str) -> bool:
    data = load_topics()
    if chat_key not in data or thread_key not in data[chat_key]:
        return False
    data[chat_key].pop(thread_key)
    if not data[chat_key]:
        data.pop(chat_key)
    save_topics(data)
    return True


class TopicRecord(TypedDict):
    chat_key: str
    thread_key: str
    name: str
    system_prompt: str


def list_all_topics() -> list[TopicRecord]:
    """បញ្ជីរាបស្មើនៃ topic ទាំងអស់ រួមគ្រប់ chat — ងាយប្រើសម្រាប់បង្ហាញក្នុង web form"""
    records: list[TopicRecord] = []
    for chat_key, threads in load_topics().items():
        for thread_key, info in threads.items():
            records.append(
                TopicRecord(
                    chat_key=chat_key,
                    thread_key=thread_key,
                    name=info["name"],
                    system_prompt=info["system_prompt"],
                )
            )
    return records
