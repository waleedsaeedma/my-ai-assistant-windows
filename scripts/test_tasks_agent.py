"""End-to-end test: the AI manages tasks by chat (temporary task list, not your real one).
We check the saved tasks, not just what the AI says.

Run:  .venv\\Scripts\\python.exe scripts\\test_tasks_agent.py
"""

import asyncio
import sys
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langgraph.types import Command  # noqa: E402

import tasks.store as ts  # noqa: E402
from agent.graph import build_assistant  # noqa: E402
from tasks.store import TaskStore  # noqa: E402
from tasks.tools import TASK_TOOLS  # noqa: E402

results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'[PASS]' if ok else '[FAIL]'} {name}" + (f"\n        {detail}" if detail else ""))


async def run(a, thread, text, policy):
    cfg = {"configurable": {"thread_id": thread}}
    asked = []
    out = await a.agent.ainvoke({"messages": [HumanMessage(text)]}, config=cfg)
    for _ in range(6):
        pending = out.get("__interrupt__")
        if not pending:
            break
        actions = pending[0].value["actions"]
        asked += actions
        out = await a.agent.ainvoke(Command(resume={"decisions": [policy(x) for x in actions]}), config=cfg)
    used = [tc["name"] for m in out["messages"] if isinstance(m, AIMessage) for tc in m.tool_calls]
    return str(out["messages"][-1].text or ""), asked, used


def approve(_):
    return {"type": "approve"}


def reject(_):
    return {"type": "reject", "message": "test: not now"}


def next_weekday(now: datetime, weekday: int) -> datetime:
    days = (weekday - now.weekday()) % 7 or 7
    return now + timedelta(days=days)


async def main() -> int:
    ts._store = TaskStore(Path(tempfile.mkdtemp(prefix="tasks_agent_")) / "tasks.db")
    s = ts.store()
    a = build_assistant(tools=TASK_TOOLS)
    thread = str(uuid.uuid4())
    now = datetime.now()
    tomorrow9 = (now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)

    ans, asked, used = await run(a, thread, "remind me tomorrow at 9 to call the IND", approve)
    t = s.list()
    card = asked[0] if asked else {}
    check("1. 'Remind me tomorrow at 9': asks first (card shows the time), then saves it for tomorrow 09:00",
          asked and t and t[0].due == tomorrow9 and "ind" in t[0].title.lower()
          and any("tomorrow 09:00" in str(f["value"]) for f in card.get("fields", [])),
          f"card={[(f['label'], f['value']) for f in card.get('fields', [])]} | saved={[(x.title, x.due) for x in t]} | {ans[:120]!r}")

    ans, asked, used = await run(a, thread, "what are my tasks?", approve)
    check("2. 'What are my tasks?': lists them without asking", not asked and "list_tasks" in used and "ind" in ans.lower(),
          f"used={used} | {ans[:140]!r}")

    friday = next_weekday(now, 4).replace(hour=14, minute=0, second=0, microsecond=0)
    ans, asked, used = await run(a, thread, "move that reminder to friday at 2 pm", approve)
    t = s.list()
    check("3. 'Move it to Friday 2 pm': asks, then the reminder is on the coming Friday 14:00",
          asked and t and t[0].due == friday, f"saved={[(x.title, x.due) for x in t]} expected={friday} | used={used}")

    ans, asked, used = await run(a, thread, "remind me in 2 hours to drink water", reject)
    check("4. Rejected task is not saved", asked and len(s.list()) == 1, f"asked={len(asked)} | tasks={len(s.list())}")

    ans, asked, used = await run(a, thread, "remind me in 2 hours to drink water", approve)
    water = [x for x in s.list() if "water" in x.title.lower()]
    check("5. 'In 2 hours': saved about 2 hours from now",
          water and abs((water[0].due - (now + timedelta(hours=2))).total_seconds()) < 6 * 60,
          f"saved={[(x.title, x.due) for x in water]}")

    ans, asked, used = await run(a, thread, "I called the IND, mark it done", approve)
    ind = [x for x in s.list(include_done=True) if "ind" in x.title.lower()]
    check("6. 'Mark it done': asks, then the task is done", asked and ind and ind[0].status == "done",
          f"used={used} | {[(x.title, x.status) for x in ind]}")

    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
