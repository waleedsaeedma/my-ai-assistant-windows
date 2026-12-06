"""Global hotkey (Alt+A by default): works in any app."""

from __future__ import annotations

import logging
import threading
from typing import Callable

import keyboard

log = logging.getLogger("assistant.hotkey")


def register(combo: str, callback: Callable[[], None]) -> None:
    """Call `callback` whenever `combo` is pressed anywhere in Windows.

    suppress=True stops the key from also reaching the app you're in
    (so Alt+A doesn't type an "a" there).
    """
    def fire() -> None:
        # Run outside the keyboard hook thread so the keyboard never freezes.
        threading.Thread(target=callback, daemon=True).start()

    keyboard.add_hotkey(combo, fire, suppress=True, trigger_on_release=False)
    log.info("Hotkey %s registered", combo)


def unregister_all() -> None:
    try:
        keyboard.unhook_all()
    except Exception:  # noqa: BLE001
        pass
