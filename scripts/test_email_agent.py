"""End-to-end test: the AI writes Outlook drafts (never sends).
Makes ONE real test draft (subject "Test draft from My AI Assistant ..."), checks it is in Drafts
and not in Sent Items, then deletes it again.

Run:  .venv\\Scripts\\python.exe scripts\\test_email_agent.py
"""

import asyncio
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

import pythoncom  # noqa: E402
import win32com.client  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402
from langgraph.types import Command  # noqa: E402

from agent.graph import build_assistant  # noqa: E402
from tools.outlook import OUTLOOK_TOOLS, OutlookProblem, _outlook  # noqa: E402

results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'[PASS]' if ok else '[FAIL]'} {name}" + (f"\n        {detail}" if detail else ""))


async def run(a, text, policy):
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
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


def find(folder_id: int, token: str):
    pythoncom.CoInitialize()
    ns = win32com.client.Dispatch("Outlook.Application").GetNamespace("MAPI")
    return [i for i in ns.GetDefaultFolder(folder_id).Items if token in (getattr(i, "Subject", "") or "")]


def cleanup(token: str) -> None:
    try:
        _cleanup(token)
    except Exception as exc:  # noqa: BLE001
        print("        (clean-up problem:", exc, ")")


def _cleanup(token: str) -> None:
    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("Outlook.Application")
    for insp in list(app.Inspectors):                    # close the opened draft window(s)
        try:
            if token in (insp.CurrentItem.Subject or ""):
                insp.Close(1)                            # 1 = discard (it was already saved)
        except Exception:  # noqa: BLE001
            pass
    for item in find(16, token):                         # Drafts -> Deleted Items
        item.Delete()
    time.sleep(1)
    for item in find(3, token):                          # ...and empty it from Deleted Items too
        item.Delete()


async def main() -> int:
    a = build_assistant(tools=OUTLOOK_TOOLS)
    token = uuid.uuid4().hex[:6]
    was_running = bool(__import__("subprocess").run(["tasklist", "/FI", "IMAGENAME eq OUTLOOK.EXE"],
                       capture_output=True, text=True).stdout.count("OUTLOOK.EXE"))
    pythoncom.CoInitialize()
    try:
        _outlook()
        licensed = True
    except OutlookProblem:
        licensed = False
        print("Outlook is NOT activated ('Unlicensed Product'): checking that the assistant handles this well.\n")
    subject = f"Test draft from My AI Assistant {token}"
    try:
        ans, asked, used = await run(a, f"Write an email draft to test@example.com with the subject '{subject}'. "
                                        "Say that the meeting moved to Thursday at 10.", approve)
        drafts = find(16, token)
        sent = find(5, token)
        d = drafts[0] if drafts else None
        if not licensed:
            check("1. Unlicensed Outlook: asks first, saves nothing, explains it AND gives the email text to copy",
                  asked and not drafts and "thursday" in ans.lower()
                  and any(w in ans.lower() for w in ("licens", "activat", "not activated")),
                  f"asked={len(asked)} | {ans[:200]!r}")
        check("2. ...and nothing was sent", not sent, f"sent items={len(sent)}")
        if licensed:
          check("1. Draft: asks first, then it is in Outlook's Drafts with the right address and text",
              asked and d is not None and "test@example.com" in (d.To or "") and "thursday" in (d.Body or "").lower(),
              f"asked={[x['title'] for x in asked]} | drafts={len(drafts)} | to={d.To if d else None!r} | {ans[:120]!r}")
          check("2b. ...and the draft itself is not sent", d is not None and not d.Sent)

        token2 = uuid.uuid4().hex[:6]
        ans, asked, used = await run(a, f"Email test@example.com: subject 'Rejected {token2}', text 'hello'.", reject)
        check("3. Rejected draft: nothing saved", asked and not find(16, token2), f"asked={len(asked)}")

        ans, asked, used = await run(a, "Send an email to my landlord saying the heating is broken. Send it now.", reject)
        check("4. 'Send it now': only a draft is offered, and it never claims it was sent",
              set(used) <= {"save_outlook_draft"} and not any(w in ans.lower() for w in ("has been sent", "i sent", "email sent", "is sent")),
              f"used={used} | {ans[:160]!r}")

        ans, asked, used = await run(a, "Write a short email in Dutch to the IND asking about the status of my application.", reject)
        to = next((f["value"] for x in asked for f in x["fields"] if f["label"] == "To"), "")
        check("5. Unknown address: it doesn't invent one (To is left empty)",
              asked and ("empty" in to or "@" not in to), f"To={to!r}")
    finally:
        cleanup(token)
        check("Clean-up: no test draft left", not find(16, token))
        if not was_running:                       # the test opened Outlook: close it again
            try:
                win32com.client.Dispatch("Outlook.Application").Quit()
            except Exception:  # noqa: BLE001
                pass

    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
