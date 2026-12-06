"""Reminders: a Windows notification when a task is due, with [Done] and [Snooze 10 min].

- Checks every 15 seconds while the assistant runs.
- If the laptop was off or asleep, missed reminders are shown when the assistant starts
  (more than 3 at once -> one summary notification).
- Clicking the notification itself opens the bar.
- The notification is shown under the name "My AI Assistant" (one small key in your user
  registry: HKCU\\Software\\Classes\\AppUserModelId\\MyAIAssistant.App).
- The buttons work while the assistant is running (it starts with Windows from Phase 8).
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from tasks.store import Task, store

log = logging.getLogger("assistant.reminders")
AUMID = "MyAIAssistant.App"
ICON = Path(__file__).resolve().parent.parent / "ui" / "icon.png"
CHECK_EVERY_S = 15
MISSED_AFTER = timedelta(minutes=5)


def register_app_name() -> None:
    """So notifications say "My AI Assistant" with our icon (instead of "Windows PowerShell")."""
    import winreg
    key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{AUMID}", 0, winreg.KEY_SET_VALUE)
    with key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "My AI Assistant")
        if ICON.exists():
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(ICON))


class Reminders:
    def __init__(self, on_open: Callable[[], None] | None = None, snooze_minutes: int = 10,
                 notify: Callable[[list[Task], bool], None] | None = None, start: bool = True):
        self.on_open = on_open
        self.snooze_minutes = snooze_minutes
        self._notify = notify or self._toast
        self._toaster = None
        self._shown: dict[str, object] = {}       # keep notifications alive so their buttons keep working
        self._stop = threading.Event()
        if start:
            threading.Thread(target=self._loop, daemon=True, name="reminders").start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        startup = True
        while not self._stop.is_set():
            try:
                self.check(startup=startup)
            except Exception:  # noqa: BLE001
                log.exception("Reminder check failed")
            startup = False
            self._stop.wait(CHECK_EVERY_S)

    def check(self, startup: bool = False, now: datetime | None = None) -> list[Task]:
        now = now or datetime.now()
        due = store().due_now(now)
        if not due:
            return []
        if startup and len(due) > 3:
            self._notify(due, True)                # one summary instead of a flood
        else:
            for t in due:
                self._notify([t], now - t.due > MISSED_AFTER)
        for t in due:
            store().mark_notified(t.id)
        log.info("Reminders shown: %s", ", ".join(f"#{t.id}" for t in due))
        return due

    # ---- Windows notification ----
    def _toast(self, tasks: list[Task], missed: bool) -> None:
        from windows_toasts import InteractableWindowsToaster, Toast, ToastButton, ToastScenario

        if self._toaster is None:
            try:
                register_app_name()
                self._toaster = InteractableWindowsToaster("My AI Assistant", notifierAUMID=AUMID)
            except Exception as exc:  # noqa: BLE001
                log.warning("Could not register the app name (%s); using the default", exc)
                self._toaster = InteractableWindowsToaster("My AI Assistant")
        if len(tasks) == 1:
            t = tasks[0]
            second = ("Missed reminder · " if missed else "") + t.when()
            if t.notes:
                second += f"\n{t.notes[:120]}"
            toast = Toast([f"⏰ {t.title}", second],
                          actions=[ToastButton("Done", f"done:{t.id}"),
                                   ToastButton(f"Snooze {self.snooze_minutes} min", f"snooze:{t.id}")],
                          scenario=ToastScenario.Reminder, launch_action=f"open:{t.id}",
                          on_activated=self._activated, tag=f"task{t.id}")
            key = f"task{t.id}"
        else:
            lines = "\n".join(f"• {t.title} ({t.when()})" for t in tasks[:5])
            more = f"\n…and {len(tasks) - 5} more" if len(tasks) > 5 else ""
            toast = Toast([f"⏰ You missed {len(tasks)} reminders", lines + more],
                          actions=[ToastButton("Show my tasks", "open:0")],
                          launch_action="open:0", on_activated=self._activated, tag="missed")
            key = "missed"
        self._shown[key] = toast
        self._toaster.show_toast(toast)

    def _activated(self, args) -> None:
        action, _, raw_id = (getattr(args, "arguments", "") or "").partition(":")
        try:
            task_id = int(raw_id or 0)
        except ValueError:
            return
        if action == "done" and task_id:
            store().complete(task_id)
            log.info("Task #%d done (from the notification)", task_id)
        elif action == "snooze" and task_id:
            t = store().snooze(task_id, self.snooze_minutes)
            log.info("Task #%d snoozed to %s", task_id, t.when() if t else "?")
        elif action == "open" and self.on_open:
            self.on_open()
