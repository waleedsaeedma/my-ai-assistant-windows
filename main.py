"""My AI Assistant: start here (the desktop / Start-menu shortcut runs this).

    pythonw main.py                    start (or, if it already runs, open the bar)
    pythonw main.py --background       start quietly in the tray (used by "start with Windows")
    pythonw main.py --ask-folder "X"   folder right-click menu: open the bar about folder X
    pythonw main.py --private "X"      folder right-click menu: make folder X private
    pythonw main.py --never-touch "X"  folder right-click menu: never touch folder X
    python  main.py --uninstall        remove start-with-Windows, shortcuts and the right-click menu
    python  main.py --uninstall --remove-data   ...and also delete your data and the saved Gemini key
    python  main.py --quit             close the running assistant (used by the installer)

This file stays small on purpose: right-click actions and "open the bar" run in a
moment because the AI parts (in app.py) are only loaded when the app really starts.
"""

from __future__ import annotations

import sys
from pathlib import Path


def quit_running(wait_s: float = 15) -> bool:
    """Ask a running assistant to close, and wait until it has. True = nothing runs now."""
    import time
    from desktop import ipc, settings_file, winfocus
    if not winfocus.is_running():
        return True
    ipc.send(settings_file.data_folder(), "quit")
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        if not winfocus.is_running():
            return True
        time.sleep(0.3)
    return False


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    first = args[0] if args else ""

    import app_paths
    app_paths.ensure_config()                    # settings + safety rules exist (and know new features)

    if first in ("--private", "--never-touch") and len(args) >= 2:
        from desktop.commands import add_folder_from_menu
        return add_folder_from_menu("private" if first == "--private" else "never", args[1])

    if first == "--quit":
        return 0 if quit_running() else 1

    if first == "--uninstall":
        quit_running()
        from desktop import settings_file, windows_setup
        settings_file.update("start_with_windows", False)
        settings_file.update("folder_right_click_menu", False)
        import os
        if os.environ.get("MYAI_NO_WINDOWS_SETUP"):  # (the installer test leaves Windows alone)
            print("Windows set-up left as it is (MYAI_NO_WINDOWS_SETUP).")
        else:
            for line in windows_setup.remove_all():
                print(line)
        if "--remove-data" in args:              # the uninstaller asks you first
            import shutil
            from agent import keystore
            keystore.delete_key()
            data = app_paths.data_dir().resolve()
            if len(data.parts) > 2 and data != Path.home().resolve():   # never a drive or your home folder
                shutil.rmtree(data, ignore_errors=True)
            print("Your data (settings, chats, tasks, logs, backups) and the saved key are deleted.")
        else:
            print("Done. Your settings, chats and tasks are kept. Start the assistant again to put it back.")
        return 0

    background = first == "--background"
    cmd, arg = ("ask_folder", args[1]) if first == "--ask-folder" and len(args) >= 2 else ("show", "")

    from desktop import ipc, settings_file, winfocus
    if not winfocus.single_instance():
        if not background:                       # already running: just open the bar
            import time
            for _ in range(20):                  # (it may still be starting up)
                if ipc.send(settings_file.data_folder(), cmd, arg):
                    break
                time.sleep(0.5)
        return 0

    from app import run                          # the real app (loads the AI)
    return run(background=background, first=(cmd, arg))


if __name__ == "__main__":
    sys.exit(main())
