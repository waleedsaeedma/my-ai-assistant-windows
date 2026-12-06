"""Backups: copy a file BEFORE the assistant changes or replaces it.

Saved in  %LOCALAPPDATA%\\MyAgent\\backups\\<date>\\<time>_<file name>
(that folder is on the never-touch list, so the AI can't delete backups).
Backups older than 30 days are removed when the app starts.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BACKUP_BYTES = 200 * 1024 * 1024
KEEP_DAYS = 30
log = logging.getLogger("assistant.backups")


def backup_root() -> Path:
    settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    return Path(os.path.expandvars(settings["data_folder"])) / "backups"


def _targets(tool: str, args: dict) -> list[str]:
    if tool == "write_file":
        return [args.get("path", "")]
    if tool == "edit_block":
        return [args.get("file_path", "")]
    if tool == "write_pdf":
        return [args.get("outputPath") or args.get("path", "")]
    if tool == "move_file":
        return [args.get("destination", "")]      # only if something would be replaced
    return []


def before_change(tool: str, args: dict) -> list[str]:
    """Back up every existing file this action could change. Returns backup paths."""
    made: list[str] = []
    for raw in _targets(tool, args):
        if not raw:
            continue
        src = Path(os.path.expanduser(os.path.expandvars(raw)))
        if not src.is_file():
            continue
        if src.stat().st_size > MAX_BACKUP_BYTES:
            log.warning("Not backing up %s: larger than 200 MB", src)
            continue
        now = datetime.now()
        folder = backup_root() / now.strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{now.strftime('%H%M%S')}_{src.name}"
        n = 1
        while dest.exists():
            dest = folder / f"{now.strftime('%H%M%S')}_{n}_{src.name}"
            n += 1
        shutil.copy2(src, dest)
        made.append(str(dest))
        log.info("Backup: %s -> %s", src, dest)
    return made


def prune_old() -> None:
    root = backup_root()
    if not root.exists():
        return
    limit = time.time() - KEEP_DAYS * 86400
    for day in root.iterdir():
        if day.is_dir() and day.stat().st_mtime < limit:
            shutil.rmtree(day, ignore_errors=True)
