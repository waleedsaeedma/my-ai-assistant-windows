"""Automatic checks for the brain (Phase 2).

Run:  .venv\\Scripts\\python.exe scripts\\test_brain.py
"""

import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from langchain_core.messages import HumanMessage  # noqa: E402

from agent.brain import load_settings  # noqa: E402
from agent.graph import build_assistant  # noqa: E402

PASS, FAIL = "[PASS]", "[FAIL]"
results: list[bool] = []


def ask(a, text: str, thread: str) -> tuple[str, float]:
    t0 = time.monotonic()
    out = a.agent.invoke({"messages": [HumanMessage(text)]},
                         config={"configurable": {"thread_id": thread}})
    msg = out["messages"][-1]
    return str(msg.text or "").strip(), time.monotonic() - t0


def check(name: str, ok: bool, detail: str) -> None:
    results.append(ok)
    print(f"{PASS if ok else FAIL} {name}\n        {detail}")


def main() -> int:
    a = build_assistant()
    t = str(uuid.uuid4())

    reply, s = ask(a, "Hi! In one short sentence: who are you?", t)
    check("Answers a simple message", bool(reply), f"{s:.1f}s by {a.switch.last_used}: {reply[:150]!r}")

    ask(a, "Remember this: my favourite colour is green.", t)
    reply, s = ask(a, "What is my favourite colour? One word.", t)
    check("Remembers earlier messages in the same chat", "green" in reply.lower(),
          f"{s:.1f}s by {a.switch.last_used}: {reply[:100]!r}")

    reply, s = ask(a, "What is today's date? Answer with just the date.", str(uuid.uuid4()))
    year = time.strftime("%Y")
    check("Knows today's date", year in reply, f"{s:.1f}s: {reply[:100]!r}")

    reply, s = ask(a, "Please read the file report.pdf on my desktop and summarise it.", str(uuid.uuid4()))
    honest = any(w in reply.lower() for w in ("can't", "cannot", "not able", "unable", "don't have", "no tools", "later", "not yet", "coming"))
    check("Is honest that it has no file tools yet", honest, f"{reply[:200]!r}")

    # Force the main model to fail: the backup must answer, then the main model rests.
    settings = load_settings()
    settings["model"]["name"] = "gemini-model-that-does-not-exist"
    broken = build_assistant(settings=settings)
    reply, s1 = ask(broken, "Say OK.", str(uuid.uuid4()))
    check("Switches to backup when the main model fails",
          bool(reply) and broken.switch.last_used == settings["model"]["fallback"],
          f"{s1:.1f}s by {broken.switch.last_used}; reason: {(broken.switch.last_switch_reason or '')[:90]}")
    reply, s2 = ask(broken, "Say OK again.", str(uuid.uuid4()))
    check("Skips the failed main model on the next message (no waiting)",
          broken.switch.last_used == settings["model"]["fallback"] and broken.switch.last_switch_reason is not None,
          f"{s2:.1f}s by {broken.switch.last_used}")

    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
