"""What the folder right-click menu does when you pick "Make private" or "Never touch".

Runs as a quick separate start (main.py --private "folder"), without loading the AI,
changes config/safety.json and shows a Windows notification with the result.
The running assistant notices the change by itself.
"""

from __future__ import annotations

import logging

from safety import folders

log = logging.getLogger("assistant.commands")
AUMID = "MyAIAssistant.App"


def notify(title: str, text: str) -> None:
    try:
        from windows_toasts import InteractableWindowsToaster, Toast
        toaster = InteractableWindowsToaster("My AI Assistant", notifierAUMID=AUMID)
        toaster.show_toast(Toast([title, text]))
    except Exception:  # noqa: BLE001 - fall back to a simple message box
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, f"My AI Assistant: {title}", 0x40)


def add_folder_from_menu(kind: str, path: str) -> int:
    changed, message = folders.add(kind, path)
    title = ("Folder is now private" if kind == "private" else "Folder is now never-touch") if changed else "No change"
    notify(title, message)
    return 0 if changed else 1
