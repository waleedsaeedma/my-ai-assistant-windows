"""Action log: one line per tool call, with the safety decision and the result.

File: %LOCALAPPDATA%\\MyAgent\\logs\\actions-<date>.jsonl  (protected, the AI can't edit it)
Long text (file contents) is NOT stored, only its length.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_lock = threading.Lock()


def _logs_dir() -> Path:
    settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    folder = Path(os.path.expandvars(settings["data_folder"])) / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _short(value):
    if isinstance(value, str) and len(value) > 200:
        return f"<{len(value)} characters>"
    if isinstance(value, list):
        return [_short(v) for v in value[:20]]
    if isinstance(value, dict):
        return {k: _short(v) for k, v in value.items()}
    return value


def log_action(tool: str, args: dict, **info) -> None:
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "tool": tool, "args": _short(args), **info}
    line = json.dumps(entry, ensure_ascii=False, default=str)
    path = _logs_dir() / f"actions-{datetime.now():%Y-%m-%d}.jsonl"
    with _lock, open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
