"""New-folder watch: when a folder with a personal-sounding name appears, ask "make it private?".

Watches Desktop, Documents and Downloads (only folders made directly in them, also when a
"New folder" is renamed). Uses the same keywords as the guards (passport, bank, verzekering, جواز...).
A notification asks: [Make private] [No thanks]. Each folder is asked about only once.
Nothing is changed without your click.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable

from safety import folders, guards

log = logging.getLogger("assistant.folderwatch")
AUMID = "MyAIAssistant.App"


def watched_places() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    try:
        from win32com.shell import shell, shellcon
        desktop = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0))
        documents = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PERSONAL, None, 0))
    except Exception:  # noqa: BLE001
        desktop, documents = home / "Desktop", home / "Documents"
    return [p for p in {desktop, documents, home / "Downloads"} if p.is_dir()]


def needs_asking(path: str) -> list[str]:
    """Keywords in the folder's own name, if it isn't protected yet; else []."""
    if not os.path.isdir(path):
        return []
    hits = guards.private_name_hits(Path(path).name)
    if not hits or guards.in_private_folder(path) or guards.path_problem(path):
        return []
    return hits


class FolderWatch:
    def __init__(self, data_folder: Path, ask: Callable[[str, list[str]], None] | None = None):
        self._asked_file = data_folder / "folder_watch_asked.json"
        try:
            self._asked = set(json.loads(self._asked_file.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            self._asked = set()
        self._ask = ask or self._toast
        self._toaster = None
        self._shown: dict[str, object] = {}
        self._pending: dict[str, float] = {}
        self._lock = threading.Lock()
        self._observer = None

    # ---------- watching ----------
    def start(self) -> None:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        watch = self

        class Handler(FileSystemEventHandler):
            def on_created(self, event):
                if event.is_directory:
                    watch.seen(event.src_path)

            def on_moved(self, event):               # "New folder" renamed to "Passport scans"
                if event.is_directory:
                    watch.seen(event.dest_path)

        self._observer = Observer()
        for place in watched_places():
            self._observer.schedule(Handler(), str(place), recursive=False)
        self._observer.daemon = True
        self._observer.start()
        threading.Thread(target=self._loop, daemon=True, name="folder-watch").start()
        log.info("Watching for new personal folders in %d places", len(watched_places()))

    def stop(self) -> None:
        if self._observer:
            self._observer.stop()

    def seen(self, path: str) -> None:
        with self._lock:                             # wait a moment: it may still be renamed
            self._pending[os.path.normpath(path)] = time.monotonic() + 4

    def _loop(self) -> None:
        while True:
            time.sleep(1)
            now = time.monotonic()
            with self._lock:
                ready = [p for p, t in self._pending.items() if t <= now]
                for p in ready:
                    del self._pending[p]
            for p in ready:
                try:
                    self.check(p)
                except Exception:  # noqa: BLE001
                    log.exception("Folder check failed")

    def check(self, path: str) -> bool:
        key = os.path.normcase(path)
        if key in self._asked:
            return False
        hits = needs_asking(path)
        if not hits:
            return False
        self._asked.add(key)
        try:
            self._asked_file.write_text(json.dumps(sorted(self._asked)), encoding="utf-8")
        except OSError:
            pass
        self._ask(path, hits)
        return True

    # ---------- the question ----------
    def _toast(self, path: str, hits: list[str]) -> None:
        from windows_toasts import InteractableWindowsToaster, Toast, ToastButton
        if self._toaster is None:
            self._toaster = InteractableWindowsToaster("My AI Assistant", notifierAUMID=AUMID)
        toast = Toast([f"🔒 New folder: {Path(path).name}",
                       "It sounds personal. Should the assistant ask you before reading files in it?"],
                      actions=[ToastButton("Make private", f"private|{path}"),
                               ToastButton("No thanks", f"no|{path}")],
                      on_activated=self._clicked)
        self._shown[path] = toast                     # keep it alive so the buttons work
        self._toaster.show_toast(toast)

    def _clicked(self, event) -> None:
        action, _, path = str(getattr(event, "arguments", "") or "").partition("|")
        if action == "private" and path:
            changed, message = folders.add("private", path)
            log.info("Folder watch: made a new folder private: %s", changed)
            from desktop.commands import notify
            notify("Folder is now private" if changed else "No change", message)
