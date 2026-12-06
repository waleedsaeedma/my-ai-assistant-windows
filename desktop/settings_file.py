"""Read and change config/settings.json (from the settings window and the tray menu).

Only these keys can be changed from the app; anything else is refused.
The AI can't change settings: config/ is on the never-touch list.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_FILE = ROOT / "config" / "settings.json"
_lock = threading.Lock()

# key -> (check, how it is stored). "voice.talk_back" = settings["voice"]["talk_back"].
EDITABLE = {
    "hotkey": str,
    "voice.talk_back": bool,
    "voice.talk_back_only_when_spoken": bool,
    "show_my_work": bool,
    "start_with_windows": bool,
    "folder_right_click_menu": bool,
    "reminder_snooze_minutes": int,
    "save_chats": bool,
    "keep_chats_days": int,
    "selection_hotkey": str,
    "morning_summary": str,
    "watch_new_folders": bool,
}


def load() -> dict:
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))


def get(settings: dict, key: str, default=None):
    node = settings
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def data_folder(settings: dict | None = None) -> Path:
    settings = settings or load()
    return Path(os.path.expandvars(settings.get("data_folder", r"%LOCALAPPDATA%\MyAgent")))


def update(key: str, value) -> dict:
    """Change one setting, save the file, return all settings."""
    if key not in EDITABLE:
        raise ValueError(f"This setting can't be changed here: {key}")
    kind = EDITABLE[key]
    if kind is bool:
        value = bool(value)
    elif kind is int:
        value = int(value)
        if not 0 <= value <= 3650:
            raise ValueError("Number out of range")
    else:
        value = str(value).strip().lower()
    with _lock:
        settings = load()
        node = settings
        parts = key.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
        tmp = SETTINGS_FILE.with_name(SETTINGS_FILE.name + ".tmp")
        tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, SETTINGS_FILE)
    return settings
