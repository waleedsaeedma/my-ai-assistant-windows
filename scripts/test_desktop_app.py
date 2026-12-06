"""Phase 8 tests: folder lists, settings file, Windows set-up, pipe, saved chats.

Uses TEST copies (temp safety.json / settings.json, test registry names, temp shortcut),
so your real settings, menu and autostart are not changed. One part talks to Gemini
(2 short questions) to check a chat is remembered after a restart.

Run:  .venv\\Scripts\\python.exe scripts\\test_desktop_app.py
"""

import asyncio
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from safety import folders, guards  # noqa: E402

results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'[PASS]' if ok else '[FAIL]'} {name}" + (f"\n        {detail}" if detail else ""))


def test_folders(tmp: Path) -> None:
    print("\n-- Folder lists (temp copy of safety.json) --")
    real = guards.SAFETY_FILE
    guards.SAFETY_FILE = tmp / "safety.json"
    shutil.copy(ROOT / "config" / "safety.example.json", guards.SAFETY_FILE)
    try:
        box = tmp / "Some folder"
        (box / "inner").mkdir(parents=True)
        f = box / "notes.txt"
        f.write_text("hello", encoding="utf-8")

        ok, msg = folders.add("private", str(box))
        v = guards.assess("read_file", {"path": str(f)})
        check("1. Add private folder -> reading a file in it now asks", ok and v.action == "ask", f"{msg} | {v.action}")
        ok, msg = folders.add("private", str(box / "inner"))
        check("2. A folder inside a private folder: 'already private'", not ok and "already" in msg, msg)

        ok, msg = folders.add("never", str(box))
        v = guards.assess("read_file", {"path": str(f)})
        check("3. Add never-touch -> blocked even with approval", ok and v.action == "block", f"{msg} | {v.action}")

        ok, msg = folders.remove("never", r"C:\Windows")
        check("4. Built-in never-touch place can't be removed", not ok and "built in" in msg, msg)
        locked = {x["path"]: x["locked"] for x in folders.listing()["never"]}
        check("5. Listing marks built-in places as locked, yours as removable",
              locked.get(r"C:\Windows") is True and locked.get(str(box)) is False)

        ok1, _ = folders.remove("never", str(box))
        ok2, _ = folders.remove("private", str(box))
        v = guards.assess("read_file", {"path": str(f)})
        check("6. You can remove your own folders again", ok1 and ok2 and v.action == "allow", v.action)

        bad = [folders.add("private", p)[0] for p in (r"\\server\share", str(tmp / "missing"), "relative\\x", "")]
        check("7. Network / missing / relative / empty folders are refused", not any(bad))

        from desktop import commands
        shown = []
        commands.notify = lambda title, text: shown.append((title, text))
        code = commands.add_folder_from_menu("private", str(box))
        check("8. Right-click 'Make private' adds it and shows a notification",
              code == 0 and shown and "private" in shown[0][0].lower() and guards.rules().private_folders)
    finally:
        guards.SAFETY_FILE = real


def test_settings(tmp: Path) -> None:
    print("\n-- Settings file (temp copy) --")
    from desktop import settings_file
    real = settings_file.SETTINGS_FILE
    settings_file.SETTINGS_FILE = tmp / "settings.json"
    shutil.copy(real, settings_file.SETTINGS_FILE)
    try:
        s = settings_file.update("voice.talk_back", False)
        s = settings_file.update("keep_chats_days", "90")
        check("9. Settings change and are saved (nested + numbers)",
              s["voice"]["talk_back"] is False and settings_file.load()["keep_chats_days"] == 90
              and s["model"]["name"])
        refused = []
        for key, value in (("model.name", "evil-model"), ("data_folder", "C:\\"), ("keep_chats_days", 99999)):
            try:
                settings_file.update(key, value)
            except ValueError:
                refused.append(key)
        check("10. Model, data folder and silly numbers can't be changed from the app", len(refused) == 3, str(refused))
    finally:
        settings_file.SETTINGS_FILE = real


def test_windows(tmp: Path) -> None:
    print("\n-- Windows set-up (test names) --")
    from desktop import windows_setup as ws
    name = "MyAIAssistantTEST"
    ws.set_autostart(True, value=name)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ws.RUN_KEY) as k:
        cmd = winreg.QueryValueEx(k, name)[0]
    ok = ws.autostart_on(name) and "pythonw.exe" in cmd and "main.py" in cmd and "--background" in cmd
    ws.set_autostart(False, value=name)
    check("11. Start with Windows: quiet start (pythonw, --background), and off again",
          ok and not ws.autostart_on(name), cmd)

    key = r"Software\Classes\Directory\shell\MyAIAssistantTEST"
    ws.set_folder_menu(True, key_path=key)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key + r"\shell\2private\command") as k:
        cmd = winreg.QueryValueEx(k, "")[0]
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        verb = winreg.QueryValueEx(k, "MUIVerb")[0]
    ws.set_folder_menu(False, key_path=key)
    check("12. Folder right-click menu: 'My AI Assistant' with sub-items, and removed again",
          verb == "My AI Assistant" and '--private "%1"' in cmd and not ws.folder_menu_on(key), cmd)

    lnk = tmp / "My AI Assistant.lnk"
    ws.make_shortcut(lnk)
    check("13. Shortcut made with our icon and app id", lnk.exists() and ws.shortcut_app_id(lnk) == ws.AUMID,
          ws.shortcut_app_id(lnk) if lnk.exists() else "missing")


def test_ipc(tmp: Path) -> None:
    print("\n-- Pipe between a second start and the running app --")
    from desktop import ipc
    address = r"\\.\pipe\MyAIAssistantTEST-" + uuid.uuid4().hex[:6]
    got = []
    server = ipc.Server(tmp / "data", lambda c, a: got.append((c, a)), address=address)
    ok = ipc.send(tmp / "data", "ask_folder", r"C:\Temp", address=address)
    bad = ipc.send(tmp / "data", "run_this", "calc.exe", address=address)
    time.sleep(0.3)
    check("14. 'Ask about folder' arrives; unknown commands are ignored",
          ok and not bad and got == [("ask_folder", r"C:\Temp")], str(got))
    other = tmp / "other"
    check("15. A sender without the secret key is refused", not ipc.send(other, "show", address=address))
    server.close()
    check("16. Not running -> send says so (no crash)", not ipc.send(tmp / "data", "show", address=address + "x"))


def test_light_start() -> None:
    print("\n-- Fast start for the right-click menu --")
    code = ("import sys, main, desktop.commands, desktop.ipc, desktop.settings_file, desktop.windows_setup;"
            "print(any(m.startswith(('langchain', 'langgraph', 'webview')) for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    check("17. main.py + menu actions don't load the AI (quick right-click)", out == "False", out)


def test_tray() -> None:
    print("\n-- Tray icon --")
    from desktop.tray import Tray

    class Fake:
        settings = {"hotkey": "alt+a"}
        show_my_work = talk_back = autostart = True
    t = Tray(Fake())
    time.sleep(1.5)
    ok = t.icon.visible
    t.stop()
    check("18. Tray icon appears (and goes away)", ok)


async def test_chats(tmp: Path) -> None:
    print("\n-- Saved chats --")
    from langchain_core.messages import HumanMessage
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    from agent.chats import ChatIndex, title_from
    from agent.graph import build_assistant

    idx = ChatIndex(tmp / "chats.db")
    idx.touch("a", "[spoken] what's   the weather\nin Utrecht")
    time.sleep(1.1)
    idx.touch("b", "second")
    lst = idx.list()
    check("19. Chat list: titles cleaned, newest first", [c["id"] for c in lst] == ["b", "a"]
          and lst[1]["title"] == "what's the weather in Utrecht", str(lst))
    check("20. Long titles are shortened", len(title_from("x" * 200)) == 71)
    check("21. New chats are not deleted (30 days, or 0 = keep forever)",
          idx.older_than(0) == [] and idx.older_than(30) == [] and set(idx.all_ids()) == {"a", "b"})

    tid = str(uuid.uuid4())
    cfg = {"configurable": {"thread_id": tid}}
    db = str(tmp / "chats.db")
    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        a = build_assistant(tools=[], checkpointer=saver)
        await a.agent.ainvoke({"messages": [HumanMessage("Remember: my favourite colour is teal. Just reply OK.")]}, config=cfg)
    async with AsyncSqliteSaver.from_conn_string(db) as saver:      # = the app restarted
        a = build_assistant(tools=[], checkpointer=saver)
        out = await a.agent.ainvoke({"messages": [HumanMessage("What is my favourite colour? One word.")]}, config=cfg)
        answer = str(out["messages"][-1].text or "")
        check("22. After a restart the chat is remembered", "teal" in answer.lower(), answer[:80])
        from agent.chats import chat_turns
        state = await a.agent.aget_state(cfg)
        turns = chat_turns(state.values["messages"])
        check("22b. Opening the saved chat shows both questions with their answers",
              len(turns) == 2 and turns[0]["you"].startswith("Remember") and "teal" in turns[1]["md"].lower(),
              str([(t["you"][:20], t["md"][:20]) for t in turns]))
        await saver.adelete_thread(tid)
        state = await a.agent.aget_state(cfg)
        check("23. Deleting a chat really removes it", not (state.values or {}).get("messages"))
    idx.close()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="assistant-test-"))
    try:
        test_folders(tmp)
        test_settings(tmp)
        test_windows(tmp)
        test_ipc(tmp)
        test_light_start()
        test_tray()
        asyncio.run(test_chats(tmp))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
