"""protect_folder: the AI may make the folder rules STRICTER (never looser).

"Make my Taxes folder private" -> the user approves a card -> the folder is added to
config/safety.json. There is no tool to remove a folder or loosen anything: only the
user can do that, in the window (Folders page).
"""

from __future__ import annotations

from langchain_core.tools import tool

from safety import folders


@tool
def protect_folder(path: str, level: str = "private") -> str:
    """Make a folder stricter, when the user asks for it.
    level "private": you must ask the user before reading files in it.
    level "never": you can never use the folder at all.
    path: the folder's full path. You can never remove or loosen protection; if the user
    wants that, tell them to use the window (tray menu > Chats, tasks and settings > Folders)."""
    kind = "never" if str(level).lower().startswith("never") else "private"
    changed, message = folders.add(kind, path)
    return message if changed else f"No change: {message}"


PROTECT_TOOLS = [protect_folder]
