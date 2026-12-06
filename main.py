"""My AI Assistant: start here (the desktop / Start-menu shortcut runs this).

    pythonw main.py                    start (or, if it already runs, open the bar)
    pythonw main.py --background       start quietly in the tray (used by "start with Windows")
    pythonw main.py --ask-folder "X"   folder right-click menu: open the bar about folder X
    pythonw main.py --private "X"      folder right-click menu: make folder X private
    pythonw main.py --never-touch "X"  folder right-click menu: never touch folder X
    python  main.py --uninstall        remove start-with-Windows, shortcuts and the right-click menu

This file stays small on purpose: right-click actions and "open the bar" run in a
moment because the AI parts (in app.py) are only loaded when the app really starts.
"""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    first = args[0] if args else ""

    if first in ("--private", "--never-touch") and len(args) >= 2:
        from desktop.commands import add_folder_from_menu
        return add_folder_from_menu("private" if first == "--private" else "never", args[1])

    if first == "--uninstall":
        from desktop import settings_file, windows_setup
        settings_file.update("start_with_windows", False)
        settings_file.update("folder_right_click_menu", False)
        for line in windows_setup.remove_all():
            print(line)
        print("Done. Your settings, chats and tasks are kept. Start main.py again to put it back.")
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
