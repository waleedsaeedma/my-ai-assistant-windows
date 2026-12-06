"""The AI's task tools. Adding, finishing, moving and deleting tasks ask you first
(config/safety.json: yellow); listing them runs freely."""

from __future__ import annotations

from datetime import datetime

from langchain_core.tools import tool

from tasks.store import nice_time, parse_due, store


def _line(t) -> str:
    mark = "✓ done" if t.status == "done" else ("overdue" if t.due < datetime.now() else "")
    notes = f" | notes: {t.notes}" if t.notes else ""
    return f"#{t.id} | {t.title} | {t.when()}{' | ' + mark if mark else ''}{notes}"


@tool
def add_task(title: str, due: str, notes: str = "") -> str:
    """Add a task with a reminder. due = local date and time as "YYYY-MM-DD HH:MM"
    (work it out from the current date/time in your instructions, e.g. "tomorrow at 9" ->
    the right date + " 09:00"). At that time a Windows notification pops up with Done and Snooze."""
    try:
        when = parse_due(due)
    except ValueError as exc:
        return str(exc)
    if when < datetime.now().replace(second=0, microsecond=0):
        return f"That time ({nice_time(when)}) has already passed. Ask the user for a new time."
    t = store().add(title, when, notes)
    return f"Task added: #{t.id} {t.title}, reminder {t.when()} ({t.due.strftime('%Y-%m-%d %H:%M')})."


@tool
def list_tasks(include_done: bool = False, day: str = "") -> str:
    """List the user's tasks (open ones by default), sorted by time.
    day: optional "YYYY-MM-DD" to show only that day. include_done: also show finished tasks."""
    d = None
    if day:
        try:
            d = parse_due(day[:10])
        except ValueError as exc:
            return str(exc)
    tasks = store().list(include_done=include_done, day=d)
    if not tasks:
        return "No tasks" + (f" on {d.strftime('%A %d %B')}" if d else "") + "."
    return "Tasks (#id | title | when):\n" + "\n".join(_line(t) for t in tasks)


@tool
def complete_task(task_id: int) -> str:
    """Mark a task as done (use the #id from list_tasks)."""
    t = store().get(task_id)
    if not t or t.status == "deleted":
        return f"There is no task #{task_id}. Use list_tasks to find the right id."
    store().complete(task_id)
    return f"Done: #{t.id} {t.title}."


@tool
def snooze_task(task_id: int, minutes: int = 10, new_due: str = "") -> str:
    """Move a task's reminder: by `minutes` from now, or to `new_due` ("YYYY-MM-DD HH:MM")."""
    t = store().get(task_id)
    if not t or t.status == "deleted":
        return f"There is no task #{task_id}. Use list_tasks to find the right id."
    if new_due:
        try:
            when = parse_due(new_due)
        except ValueError as exc:
            return str(exc)
        t = store().reschedule(task_id, when)
    else:
        t = store().snooze(task_id, max(1, min(int(minutes), 7 * 24 * 60)))
    return f"Moved: #{t.id} {t.title}, new reminder {t.when()}."


@tool
def delete_task(task_id: int) -> str:
    """Delete a task (use the #id from list_tasks)."""
    t = store().get(task_id)
    if not t or t.status == "deleted":
        return f"There is no task #{task_id}."
    store().delete(task_id)
    return f"Deleted: #{t.id} {t.title}."


TASK_TOOLS = [add_task, list_tasks, complete_task, snooze_task, delete_task]
