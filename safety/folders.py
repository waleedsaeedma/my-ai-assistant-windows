"""Your folder lists in config/safety.json: "private" and "never touch".

Only YOU change these: from the settings window or the folder right-click menu.
The AI has no tool for this, and config/safety.json is on the never-touch list itself.
- Adding is always possible (it only makes things stricter).
- Removing is possible for folders you added; the built-in never-touch places
  (Windows, Program Files, browser data, this assistant...) are locked.
The guards notice the change by themselves (they re-read the file when it changes).
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from safety import guards

KINDS = {"private": "private_folders", "never": "never_touch"}
_lock = threading.Lock()


def _example_file() -> Path:
    return guards.ROOT / "config" / "safety.example.json"     # (the defaults ship with the program)


def _read() -> dict:
    return json.loads(guards.SAFETY_FILE.read_text(encoding="utf-8"))


def _write(data: dict) -> None:
    path = guards.SAFETY_FILE
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)                      # all or nothing: never a half-written file


def _built_in_never() -> set[str]:
    places = {guards._norm(p) for p in guards.built_in_places()}
    try:
        places |= {guards._norm(p) for p in json.loads(_example_file().read_text(encoding="utf-8"))["never_touch"]}
    except Exception:  # noqa: BLE001
        pass
    return places


def _pretty(path: str) -> str:
    """Store paths under your user folder as %USERPROFILE%\\... (works if the user name changes)."""
    home = os.path.normcase(os.path.expanduser("~"))
    if os.path.normcase(path).startswith(home + os.sep):
        return "%USERPROFILE%" + path[len(home):]
    return path


def shown(path: str) -> str:
    return os.path.normpath(os.path.expandvars(path))


def check_folder(path: str) -> tuple[str, str | None]:
    """(clean full path, problem or None)."""
    p = str(path or "").strip().strip('"')
    if not p:
        return "", "No folder chosen."
    if p.startswith(("\\\\", "//")):
        return p, "Network folders are not supported."
    p = os.path.normpath(os.path.expandvars(p))
    if not os.path.isabs(p):
        return p, "Please use a full folder path."
    if not os.path.isdir(p):
        return p, "That folder doesn't exist."
    return p, None


def listing() -> dict:
    data = _read()
    built_in = _built_in_never()
    listed = [p for p in data.get("never_touch", [])]
    have = {guards._norm(p) for p in listed}
    extra = [p for p in guards.built_in_places() if guards._norm(p) not in have]
    return {
        "private": [{"path": shown(p), "locked": False} for p in data.get("private_folders", [])],
        "never": [{"path": shown(p), "locked": guards._norm(p) in built_in} for p in [*extra, *listed]],
    }


def add(kind: str, path: str) -> tuple[bool, str]:
    """Add a folder to "private" or "never". Returns (changed, message for you)."""
    if kind not in KINDS:
        return False, "Unknown list."
    p, problem = check_folder(path)
    if problem:
        return False, problem
    n = guards._norm(p)
    with _lock:
        data = _read()
        for root in [*guards.built_in_places(), *data.get("never_touch", [])]:
            if guards.is_within(n, guards._norm(root)):
                return False, f"{p} is already on the never-touch list (the strictest)."
        if kind == "private":
            for root in data.get("private_folders", []):
                if guards.is_within(n, guards._norm(root)):
                    return False, f"{p} is already private."
        data.setdefault(KINDS[kind], []).append(_pretty(p))
        _write(data)
    if kind == "private":
        return True, f"Private: {p}. The assistant now asks you before reading files in it."
    return True, f"Never touch: {p}. The assistant can't use this folder at all, even with your OK."


def remove(kind: str, path: str) -> tuple[bool, str]:
    if kind not in KINDS:
        return False, "Unknown list."
    n = guards._norm(str(path))
    if kind == "never" and n in _built_in_never():
        return False, "This place is built in and can't be removed."
    with _lock:
        data = _read()
        items = data.get(KINDS[kind], [])
        keep = [p for p in items if guards._norm(p) != n]
        if len(keep) == len(items):
            return False, "That folder is not on the list."
        data[KINDS[kind]] = keep
        _write(data)
    return True, f"Removed from the {'private' if kind == 'private' else 'never-touch'} list: {shown(str(path))}"
