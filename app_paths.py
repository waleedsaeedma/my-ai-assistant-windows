"""Where things are: the program folder, your data folder and your settings files.

Two ways to run:
- From the source folder (developers): settings in <project>\\config.
- Installed with Setup.exe: the program folder is replaced on every update, so YOUR settings
  live in your data folder (%LOCALAPPDATA%\\MyAgent\\config). They are copied from the
  defaults on the first start, and new defaults are added after an update (yours are kept).

The environment variable MYAI_DATA_DIR moves the data folder (used by the installer test).
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
DEFAULTS = ROOT / "config"
INSTALLED = (ROOT / "installed.txt").exists()          # written by scripts/build_installer.py


def data_dir() -> Path:
    override = os.environ.get("MYAI_DATA_DIR", "").strip()
    return Path(override) if override else Path(os.path.expandvars(r"%LOCALAPPDATA%\MyAgent"))


def config_dir() -> Path:
    return data_dir() / "config" if INSTALLED else DEFAULTS


def settings_path() -> Path:
    return config_dir() / "settings.json"


def safety_path() -> Path:
    return config_dir() / "safety.json"


def node_exe() -> str:
    """Node.js for the file and browser tools: the copy that comes with the installer,
    else the one installed on this PC (developers)."""
    bundled = ROOT / "node" / "node.exe"
    if bundled.exists():
        return str(bundled)
    return shutil.which("node") or "node"


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _merge_settings(mine: dict, defaults: dict) -> bool:
    """Add settings that are new in this version; never change the ones you have."""
    changed = False
    for key, value in defaults.items():
        if key not in mine:
            mine[key] = value
            changed = True
        elif isinstance(value, dict) and isinstance(mine[key], dict):
            changed |= _merge_settings(mine[key], value)
    return changed


def _merge_safety(mine: dict, example: dict) -> bool:
    """After an update: new tools get their default level and new protections are added.
    Only ever STRICTER: nothing you have is removed or loosened."""
    changed = False
    levels = mine.setdefault("approval_levels", {})
    known = {t for lst in levels.values() for t in lst} | set(mine.get("never_given_to_ai", []))
    for level, tools in example.get("approval_levels", {}).items():
        for t in tools:
            if t not in known:
                levels.setdefault(level, []).append(t)
                changed = True
    for key in ("never_given_to_ai", "never_touch", "always_ask_extensions"):
        have = mine.setdefault(key, [])
        for item in example.get(key, []):
            if item not in have:
                have.append(item)
                changed = True
    kws = mine.setdefault("private_name_keywords", {})
    for group, words in example.get("private_name_keywords", {}).items():
        have = kws.setdefault(group, [])
        for w in words:
            if w not in have:
                have.append(w)
                changed = True
    return changed


def ensure_config() -> None:
    """Make sure settings.json and safety.json exist (and know about new features)."""
    cfg = config_dir()
    cfg.mkdir(parents=True, exist_ok=True)
    example = DEFAULTS / "safety.example.json"
    if not safety_path().exists():
        shutil.copy(example, safety_path())                 # a fresh start: the safe defaults
    elif INSTALLED:
        mine = _read(safety_path())
        if _merge_safety(mine, _read(example)):
            _write(safety_path(), mine)
    if INSTALLED:
        if not settings_path().exists():
            shutil.copy(DEFAULTS / "settings.json", settings_path())
        else:
            mine = _read(settings_path())
            if _merge_settings(mine, _read(DEFAULTS / "settings.json")):
                _write(settings_path(), mine)
