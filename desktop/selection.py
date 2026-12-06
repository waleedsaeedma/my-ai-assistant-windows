"""Selected-text helper: select text in any app, press the hotkey (Alt+Shift+S), and the bar
opens with that text attached (Summarise / Translate / Explain / Reply buttons).

How it gets the text: it presses Ctrl+C for you, reads the clipboard, then puts your old
clipboard text back. (If you had copied a picture or files, that copy is lost; text is restored.)
Nothing is sent anywhere until you pick an action or type a question.
"""

from __future__ import annotations

import logging
import time

log = logging.getLogger("assistant.selection")
MAX_CHARS = 20_000


def _read_text() -> str | None:
    import win32clipboard
    import win32con
    for _ in range(5):                       # another app may hold the clipboard for a moment
        try:
            win32clipboard.OpenClipboard()
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.05)
    else:
        return None
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        return None
    finally:
        win32clipboard.CloseClipboard()


def _write_text(text: str | None) -> None:
    import win32clipboard
    import win32con
    try:
        win32clipboard.OpenClipboard()
    except Exception:  # noqa: BLE001
        return
    try:
        win32clipboard.EmptyClipboard()
        if text is not None:
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def grab_selection(timeout: float = 0.8) -> tuple[str, str]:
    """(selected text, title of the window it came from). Text is "" if nothing was selected."""
    import keyboard
    import win32clipboard

    from desktop.winfocus import foreground_title
    title = foreground_title()
    # Wait until you let go of the hotkey; otherwise Ctrl+C would become Ctrl+Alt+Shift+C.
    t0 = time.monotonic()
    while time.monotonic() - t0 < 1.5 and any(keyboard.is_pressed(k) for k in ("alt", "shift", "ctrl", "windows")):
        time.sleep(0.02)
    old = _read_text()
    seq = win32clipboard.GetClipboardSequenceNumber()
    keyboard.send("ctrl+c")
    deadline = time.monotonic() + timeout
    changed = False
    while time.monotonic() < deadline:
        if win32clipboard.GetClipboardSequenceNumber() != seq:
            changed = True
            time.sleep(0.05)                 # let the app finish writing
            break
        time.sleep(0.02)
    text = (_read_text() or "") if changed else ""
    if changed:
        _write_text(old)                     # put your clipboard back
    return text.strip()[:MAX_CHARS], title
