"""The tray icon (bottom right, next to the clock; maybe behind the ^ arrow).

Left-click = open the bar. Right-click = menu.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import pystray
from PIL import Image

log = logging.getLogger("assistant.tray")
ICON = Path(__file__).resolve().parent.parent / "ui" / "icon-small.png"   # robot face: clear at tray size


class Tray:
    def __init__(self, app):
        self.app = app
        Item, Menu = pystray.MenuItem, pystray.Menu
        hotkey = str(app.settings.get("hotkey", "alt+a")).title()
        menu = Menu(
            Item(f"Open  ({hotkey})", lambda: app.show(), default=True),
            Item("New chat", lambda: app.new_chat(show=True)),
            Item("Chats, tasks and settings", lambda: app.open_home()),
            Menu.SEPARATOR,
            Item("Show my work", lambda: app.toggle_setting("show_my_work"),
                 checked=lambda _: app.show_my_work),
            Item("Talk back", lambda: app.toggle_setting("voice.talk_back"),
                 checked=lambda _: app.talk_back),
            Item("Start with Windows", lambda: app.toggle_setting("start_with_windows"),
                 checked=lambda _: app.autostart),
            Menu.SEPARATOR,
            Item("Quit My AI Assistant", lambda: app.quit()),
        )
        self.icon = pystray.Icon("MyAIAssistant", Image.open(ICON), "My AI Assistant", menu)
        threading.Thread(target=self._run, daemon=True, name="tray").start()

    def _run(self) -> None:
        try:
            self.icon.run()
        except Exception:  # noqa: BLE001
            log.exception("Tray icon stopped")

    def refresh(self) -> None:
        try:
            self.icon.update_menu()
        except Exception:  # noqa: BLE001
            pass

    def set_icon(self, path: Path) -> None:
        try:
            self.icon.icon = Image.open(path)
        except Exception:  # noqa: BLE001
            log.exception("Could not change the tray icon")

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:  # noqa: BLE001
            pass
