"""Checks for tasks and reminders (no AI). Uses a temporary task list, not your real one.
The last check shows ONE real Windows notification ("Test reminder"); you can dismiss it.

Run:  .venv\\Scripts\\python.exe scripts\\test_tasks.py
"""

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

import tasks.store as ts  # noqa: E402
from safety.guards import assess  # noqa: E402
from tasks.reminders import Reminders  # noqa: E402
from tasks.store import TaskStore, nice_time, parse_due  # noqa: E402

results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'[PASS]' if ok else '[FAIL]'} {name}" + ("" if ok else f"\n        {detail}"))


def main() -> int:
    ts._store = TaskStore(Path(tempfile.mkdtemp(prefix="tasks_test_")) / "tasks.db")   # temporary list
    s = ts.store()
    now = datetime.now().replace(second=0, microsecond=0)

    print("--- times ---")
    check("'2026-12-07 09:00' understood", parse_due("2026-12-07 09:00") == datetime(2026, 12, 7, 9, 0))
    check("ISO with T, seconds and timezone understood", parse_due("2026-12-07T09:00:00+01:00") == datetime(2026, 12, 7, 9, 0))
    check("Date only = 09:00", parse_due("2026-12-07") == datetime(2026, 12, 7, 9, 0))
    try:
        parse_due("tomorrow-ish")
        check("Nonsense time is refused", False)
    except ValueError:
        check("Nonsense time is refused", True)
    check("Nice names: today / tomorrow", nice_time(now.replace(hour=14, minute=0)).startswith("today")
          and nice_time(now + timedelta(days=1)).startswith("tomorrow"))

    print("--- task list ---")
    a = s.add("Call the IND", now + timedelta(hours=2), "about the letter")
    b = s.add("Buy bread", now + timedelta(days=1))
    check("Add tasks", a.id and b.id and len(s.list()) == 2)
    s.complete(b.id)
    check("Done tasks leave the open list", [t.id for t in s.list()] == [a.id] and len(s.list(include_done=True)) == 2)
    s.delete(a.id)
    check("Deleted tasks disappear", s.list() == [] and s.get(a.id).status == "deleted")

    print("--- reminders ---")
    shown: list[tuple[list, bool]] = []
    r = Reminders(notify=lambda tasks, missed: shown.append((tasks, missed)), start=False)
    c = s.add("Take medicine", now - timedelta(minutes=1))
    r.check(now=now)
    check("A due task shows a reminder", len(shown) == 1 and shown[0][0][0].id == c.id and not shown[0][1])
    r.check(now=now + timedelta(minutes=1))
    check("...only once", len(shown) == 1)
    r._activated(SimpleNamespace(arguments=f"snooze:{c.id}"))
    t = s.get(c.id)
    check("Snooze button: 10 minutes later, reminder again then", t.status == "open" and not t.notified
          and timedelta(minutes=9) <= t.due - now <= timedelta(minutes=11))
    r.check(now=t.due)
    check("Snoozed reminder shows again at the new time", len(shown) == 2)
    r._activated(SimpleNamespace(arguments=f"done:{c.id}"))
    check("Done button: task is done", s.get(c.id).status == "done")
    opened = []
    r.on_open = lambda: opened.append(1)
    r._activated(SimpleNamespace(arguments="open:0"))
    check("Clicking the notification opens the bar", opened == [1])

    old = s.add("Old one", now - timedelta(hours=3))
    shown.clear()
    r.check(now=now)
    check("Laptop was off: missed reminder is shown and marked 'missed'", shown and shown[0][1] and shown[0][0][0].id == old.id)
    for i in range(4):
        s.add(f"Missed {i}", now - timedelta(hours=1, minutes=i))
    shown.clear()
    r.check(startup=True, now=now)
    check("Many missed at start-up: ONE summary notification", len(shown) == 1 and len(shown[0][0]) == 4)

    print("--- approvals ---")
    v1, v2 = assess("add_task", {"title": "x", "due": "2026-12-07 09:00"}), assess("list_tasks", {})
    check("Adding a task asks first; listing doesn't", v1.action == "ask" and v2.action == "allow")
    check("Deleting a task asks first", assess("delete_task", {"task_id": 1}).action == "ask")

    print("--- real Windows notification ---")
    try:
        demo = s.add("Test reminder from My AI Assistant (you can dismiss this)", now - timedelta(minutes=1))
        real = Reminders(start=False)
        real.check(now=now)
        check("A real notification was shown without errors", s.get(demo.id).notified)
    except Exception as exc:  # noqa: BLE001
        check("A real notification was shown without errors", False, repr(exc))

    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
