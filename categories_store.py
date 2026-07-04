"""
Shared JSON-backed storage for bot categories
==============================================
ប្រើដោយ bot.py សម្រាប់គ្រប់គ្រង categories។ ទិន្នន័យរក្សាទុកជា categories.json
នៅក្នុងថតដដែលនឹងឯកសារនេះ។ គ្មាន cache ក្នុង memory ទេ — គ្រប់ការហៅ
load_categories() អានឯកសារឡើងវិញ ដើម្បីឲ្យការផ្លាស់ប្តូរលេចឡើងភ្លាមៗ
ដោយមិនចាំបាច់ restart bot។
"""

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).parent / "categories.json"

# ទិន្នន័យដើម (seed) — ប្រើតែពេលឯកសារ categories.json មិនទាន់មាន
DEFAULT_CATEGORIES = [
    {
        "key": "formula_from_desc",
        "label": "បង្កើតរូបមន្តតាមការពណ៌នា",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Excel/Google Sheets។ អ្នកប្រើប្រាស់នឹងពណ៌នា"
        "ជាភាសាធម្មតានូវអ្វីដែលពួកគេចង់គណនា។ សូមផ្ដល់រូបមន្តត្រឹមត្រូវ ព្រមទាំង"
        "ពន្យល់ខ្លីៗពីរបៀបប្រើ។",
    },
    {
        "key": "explain_formula",
        "label": "ពន្យល់រូបមន្តតាមការណែនាំ",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Excel/Google Sheets។ អ្នកប្រើប្រាស់នឹងផ្ញើរូបមន្តមួយ"
        "សូមពន្យល់ន័យ និងរបៀបដំណើរការនៃរូបមន្តនោះជាជំហានៗ។",
    },
    {
        "key": "fix_error",
        "label": "ដោះស្រាយបញ្ហា Error",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Excel/Google Sheets។ អ្នកប្រើប្រាស់នឹងផ្ញើសារ Error"
        "ឬបញ្ហារូបមន្តមួយ។ សូមរកមូលហេតុ និងផ្ដល់ដំណោះស្រាយច្បាស់លាស់។",
    },
    {
        "key": "vlookup_xlookup",
        "label": "រៀបចំប្រើ VLOOKUP ឬ XLOOKUP",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Excel/Google Sheets។ សូមជួយអ្នកប្រើប្រាស់"
        "បង្កើតរូបមន្ត VLOOKUP ឬ XLOOKUP ដោយផ្អែកលើតម្រូវការរបស់ពួកគេ។",
    },
    {
        "key": "pivot_table",
        "label": "បង្កើត Pivot Table",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Excel/Google Sheets។ សូមណែនាំជំហានៗ"
        "ក្នុងការបង្កើត Pivot Table ដោយផ្អែកលើទិន្នន័យរបស់អ្នកប្រើប្រាស់។",
    },
    {
        "key": "vba_macro",
        "label": "បង្កើតកូដ VBA / Macro",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ VBA/Macro សម្រាប់ Excel។ សូមសរសេរកូដ VBA"
        "ដែលត្រឹមត្រូវ និងមានសេចក្ដីអធិប្បាយខ្លីៗ។",
    },
    {
        "key": "apps_script",
        "label": "បង្កើត Google Apps Script",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Google Apps Script សម្រាប់ Google Sheets។"
        "សូមសរសេរកូដដែលត្រឹមត្រូវ និងមានសេចក្ដីអធិប្បាយខ្លីៗ។",
    },
    {
        "key": "conditional_formatting",
        "label": "Conditional Formatting",
        "system_prompt": "អ្នកគឺជាអ្នកជំនាញ Excel/Google Sheets។ សូមណែនាំជំហានៗ"
        "ក្នុងការកំណត់ Conditional Formatting តាមតម្រូវការរបស់អ្នកប្រើប្រាស់។",
    },
]


def _slugify(label: str) -> str:
    """បម្លែង label ទៅជា key អក្សរឡាតាំង/លេខ/underscore សម្រាប់ប្រើក្នុង callback_data"""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", label.strip().lower()).strip("_")
    return slug or "category"


def load_categories() -> list[dict[str, Any]]:
    """អាន categories.json។ បើមិនទាន់មាន បង្កើតឯកសារពី DEFAULT_CATEGORIES។"""
    if not DATA_FILE.exists():
        save_categories(DEFAULT_CATEGORIES)
        return [dict(item) for item in DEFAULT_CATEGORIES]

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_categories(categories: list[dict[str, Any]]) -> None:
    """សរសេរ categories.json ជាមួយ atomic write (temp file + os.replace)
    ដើម្បីកុំឲ្យ process មួយទៀតអានឃើញឯកសារពាក់កណ្ដាល។"""
    fd, tmp_path = tempfile.mkstemp(
        dir=DATA_FILE.parent, prefix=".categories_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(categories, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, DATA_FILE)
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def find_category(key: str) -> dict[str, Any] | None:
    for item in load_categories():
        if item["key"] == key:
            return item
    return None


def _unique_key(base_key: str, categories: list[dict[str, Any]]) -> str:
    existing_keys = {item["key"] for item in categories}
    if base_key not in existing_keys:
        return base_key
    n = 2
    while f"{base_key}_{n}" in existing_keys:
        n += 1
    return f"{base_key}_{n}"


def add_category(label: str, system_prompt: str) -> dict[str, Any]:
    categories = load_categories()
    key = _unique_key(_slugify(label), categories)
    new_item = {"key": key, "label": label, "system_prompt": system_prompt}
    categories.append(new_item)
    save_categories(categories)
    return new_item


def update_category(
    key: str, *, label: str | None = None, system_prompt: str | None = None
) -> dict[str, Any] | None:
    categories = load_categories()
    for item in categories:
        if item["key"] == key:
            if label is not None:
                item["label"] = label
            if system_prompt is not None:
                item["system_prompt"] = system_prompt
            save_categories(categories)
            return item
    return None


def delete_category(key: str) -> bool:
    categories = load_categories()
    remaining = [item for item in categories if item["key"] != key]
    if len(remaining) == len(categories):
        return False
    save_categories(remaining)
    return True
