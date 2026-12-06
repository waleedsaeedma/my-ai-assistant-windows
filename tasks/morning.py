"""Morning summary: one notification a day with today's tasks (no AI, no internet).

At the time in settings ("morning_summary": "08:00"; "" = off). If the laptop was off
then, it comes at the first start later that day (until 12:00).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, time as dtime
from pathlib import Path
from typing import Callable

from tasks.store import store

log = logging.getLogger("assistant.morning")
AUMID = "MyAIAssistant.App"
LATEST_HOUR = 12


def parse_time(text: str) -> dtime | None:
    try:
        h, m = str(text).strip().split(":")
        return dtime(int(h), int(m))
    except (ValueError, TypeError):
        return None


def summary(now: datetime | None = None) -> tuple[str, str]:
    """(title, text) for today's notification."""
    now = now or datetime.now()
    today = [t for t in store().list(day=now) if t.status == "open"]
    late = [t for t in store().list() if t.status == "open" and t.due.date() < now.date()]
    greeting = "Good morning!" if now.hour < 12 else "Hello!"
    if not today:
        text = "Nothing planned for today."
    else:
        items = [f"{t.due:%H:%M} {t.title}" for t in today[:4]]
        more = f" (+{len(today) - 4} more)" if len(today) > 4 else ""
        text = f"Today ({len(today)}): " + " · ".join(items) + more
    if late:
        text += f"\nStill open from before: {len(late)}."
    return greeting, text


class MorningSummary:
    def __init__(self, data_folder: Path, get_time: Callable[[], str], on_open: Callable[[], None] | None = None,
                 notify: Callable[[str, str], None] | None = None):
        self._state = data_folder / "morning_last.txt"
        self._get_time = get_time
        self._on_open = on_open
        self._notify = notify or self._toast
        self._toaster = None
        self._shown = None
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True, name="morning").start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(20):
            try:
                self.check()
            except Exception:  # noqa: BLE001
                log.exception("Morning summary failed")

    def check(self, now: datetime | None = None) -> bool:
        now = now or datetime.now()
        at = parse_time(self._get_time())
        if at is None or now.time() < at or now.hour >= max(LATEST_HOUR, at.hour + 1):
            return False
        today = now.strftime("%Y-%m-%d")
        try:
            if self._state.read_text(encoding="utf-8").strip() == today:
                return False
        except OSError:
            pass
        self._state.write_text(today, encoding="utf-8")
        self._notify(*summary(now))
        return True

    def _toast(self, title: str, text: str) -> None:
        from windows_toasts import InteractableWindowsToaster, Toast
        if self._toaster is None:
            self._toaster = InteractableWindowsToaster("My AI Assistant", notifierAUMID=AUMID)
        toast = Toast([f"☀️ {title}", text],
                      on_activated=(lambda _e: self._on_open()) if self._on_open else None)
        self._shown = toast
        self._toaster.show_toast(toast)
