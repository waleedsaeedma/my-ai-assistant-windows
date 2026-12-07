"""Your tasks, saved on the laptop in %LOCALAPPDATA%\\MyAgent\\tasks.db (never uploaded).

A task = title + date/time (+ optional notes). When it is due, a Windows notification
pops up with [Done] and [Snooze 10 min] (see tasks/reminders.py).
Times are your laptop's local time.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import app_paths  # noqa: E402

DB_PATH = app_paths.data_dir() / "tasks.db"
_FMT = "%Y-%m-%d %H:%M"


@dataclass
class Task:
    id: int
    title: str
    due: datetime
    notes: str
    status: str            # "open" | "done" | "deleted"
    notified: bool         # the reminder for the current due time has been shown

    def when(self) -> str:
        return nice_time(self.due)


def nice_time(dt: datetime, now: datetime | None = None) -> str:
    """'today 14:00', 'tomorrow 09:00', 'Friday 12 December 09:00'."""
    now = now or datetime.now()
    days = (dt.date() - now.date()).days
    clock = dt.strftime("%H:%M")
    if days == 0:
        return f"today {clock}"
    if days == 1:
        return f"tomorrow {clock}"
    if days == -1:
        return f"yesterday {clock}"
    fmt = "%A %d %B" if dt.year == now.year else "%A %d %B %Y"
    return f"{dt.strftime(fmt)} {clock}"


def parse_due(text: str, now: datetime | None = None) -> datetime:
    """Accepts '2026-12-07 09:00', '2026-12-07T09:00', '2026-12-07' (= 09:00). Raises ValueError."""
    now = now or datetime.now()
    s = str(text or "").strip().replace("T", " ")
    s = re.sub(r"(:\d{2})(:\d{2})(\.\d+)?", r"\1", s)        # drop seconds
    s = re.sub(r"([+-]\d{2}:?\d{2}|Z)$", "", s).strip()       # drop a timezone: local time is meant
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return datetime.strptime(s, "%Y-%m-%d").replace(hour=9)
        return datetime.strptime(s, _FMT)
    except ValueError:
        raise ValueError(f"I don't understand the time {text!r}. Use the form YYYY-MM-DD HH:MM, "
                         f"for example {now.strftime('%Y-%m-%d')} 14:30.") from None


class TaskStore:
    def __init__(self, path: Path = DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.execute("""CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL, due TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open', notified INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL, done_at TEXT)""")
        self._db.commit()

    @staticmethod
    def _row(r) -> Task:
        return Task(id=r[0], title=r[1], due=datetime.strptime(r[2], _FMT), notes=r[3], status=r[4], notified=bool(r[5]))

    def _q(self, sql: str, args: tuple = ()) -> list:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur.fetchall()

    def add(self, title: str, due: datetime, notes: str = "") -> Task:
        title = " ".join(str(title).split())[:200]
        if not title:
            raise ValueError("A task needs a title.")
        with self._lock:
            cur = self._db.execute("INSERT INTO tasks (title, due, notes, created) VALUES (?, ?, ?, ?)",
                                   (title, due.strftime(_FMT), str(notes or "")[:1000], datetime.now().strftime(_FMT)))
            self._db.commit()
            new_id = cur.lastrowid
        return self.get(new_id)

    def get(self, task_id: int) -> Task | None:
        rows = self._q("SELECT id, title, due, notes, status, notified FROM tasks WHERE id = ?", (int(task_id),))
        return self._row(rows[0]) if rows else None

    def list(self, include_done: bool = False, day: datetime | None = None) -> list[Task]:
        sql = "SELECT id, title, due, notes, status, notified FROM tasks WHERE status != 'deleted'"
        args: list = []
        if not include_done:
            sql += " AND status = 'open'"
        if day is not None:
            sql += " AND substr(due, 1, 10) = ?"
            args.append(day.strftime("%Y-%m-%d"))
        return [self._row(r) for r in self._q(sql + " ORDER BY due", tuple(args))]

    def complete(self, task_id: int) -> Task | None:
        self._q("UPDATE tasks SET status = 'done', done_at = ? WHERE id = ? AND status = 'open'",
                (datetime.now().strftime(_FMT), int(task_id)))
        return self.get(task_id)

    def reschedule(self, task_id: int, due: datetime) -> Task | None:
        """New time (also used for Snooze): the reminder will show again."""
        self._q("UPDATE tasks SET due = ?, notified = 0, status = 'open' WHERE id = ? AND status != 'deleted'",
                (due.strftime(_FMT), int(task_id)))
        return self.get(task_id)

    def snooze(self, task_id: int, minutes: int = 10) -> Task | None:
        return self.reschedule(task_id, datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=minutes))

    def delete(self, task_id: int) -> Task | None:
        self._q("UPDATE tasks SET status = 'deleted' WHERE id = ?", (int(task_id),))
        return self.get(task_id)

    def due_now(self, now: datetime | None = None) -> list[Task]:
        """Open tasks whose time has come and whose reminder wasn't shown yet."""
        now = now or datetime.now()
        rows = self._q("SELECT id, title, due, notes, status, notified FROM tasks "
                       "WHERE status = 'open' AND notified = 0 AND due <= ? ORDER BY due", (now.strftime(_FMT),))
        return [self._row(r) for r in rows]

    def mark_notified(self, task_id: int) -> None:
        self._q("UPDATE tasks SET notified = 1 WHERE id = ?", (int(task_id),))


_store: TaskStore | None = None


def store() -> TaskStore:
    global _store
    if _store is None:
        _store = TaskStore()
    return _store
