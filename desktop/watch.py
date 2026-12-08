"""Watch the assistant work.

- ExplorerView ("Show my work"): when the assistant reads or changes a file, ONE File
  Explorer window shows that file selected. The same window is reused, so you don't
  get a pile of windows. It only shows files; it never opens them.
- bring_browser_to_front: puts the assistant's own Edge window (its separate profile,
  never your normal Edge) in front, so you can watch the pointer.
"""

from __future__ import annotations

import logging
import os
import queue
import subprocess
import threading
import time

import win32gui
import win32process

from desktop import winfocus

log = logging.getLogger("assistant.watch")



class ExplorerView:
    def __init__(self):
        self._q: queue.Queue[str] = queue.Queue()
        self._hwnd = 0
        threading.Thread(target=self._worker, daemon=True, name="explorer-view").start()

    def reveal(self, path: str) -> None:
        if path:
            self._q.put(path)

    # ---- all COM work happens in this one thread ----
    def _worker(self) -> None:
        import pythoncom
        pythoncom.CoInitialize()
        while True:
            path = self._q.get()
            time.sleep(0.25)                       # many files quickly: show only the last one
            while not self._q.empty():
                path = self._q.get_nowait()
            try:
                self._show(path)
            except Exception as exc:  # noqa: BLE001
                log.debug("Show my work failed for %s: %s", path, exc)

    def _windows(self):
        import win32com.client
        shell = win32com.client.Dispatch("Shell.Application")
        out = []
        for w in shell.Windows():
            try:
                if w.Document is not None and hasattr(w.Document, "Folder"):
                    out.append(w)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _ours(self):
        for w in self._windows():
            try:
                if int(w.HWND) == self._hwnd:
                    return w
            except Exception:  # noqa: BLE001
                pass
        return None

    def _show(self, path: str) -> None:
        path = os.path.normpath(path)
        if not os.path.exists(path) or path.startswith("\\\\"):
            return
        folder, item = (path, None) if os.path.isdir(path) else os.path.split(path)
        win = self._ours()
        if win is None:                            # first time (or you closed it): open a new window
            before = {int(w.HWND) for w in self._windows()}
            subprocess.Popen(f'explorer "{folder}"' if item is None else f'explorer /select,"{path}"')
            for _ in range(40):
                time.sleep(0.15)
                new = [w for w in self._windows() if int(w.HWND) not in before]
                if new:
                    self._hwnd = int(new[0].HWND)
                    win = new[0]
                    break
            if win is None:
                return
            time.sleep(0.6)                        # let the new window finish loading, then select below
        try:
            current = os.path.normcase(win.Document.Folder.Self.Path)
        except Exception:  # noqa: BLE001
            current = ""
        if current != os.path.normcase(folder):
            win.Navigate2(folder)
            for _ in range(40):
                time.sleep(0.1)
                try:
                    if not win.Busy and os.path.normcase(win.Document.Folder.Self.Path) == os.path.normcase(folder):
                        break
                except Exception:  # noqa: BLE001
                    pass
        if item:
            fi = win.Document.Folder.ParseName(item)
            if fi is not None:
                win.Document.SelectItem(fi, 1 | 4 | 8 | 16)   # select, unselect others, scroll to it, focus
        show_on_top(self._hwnd)


def _profile_mark() -> str:
    """The assistant's own Edge profile folder (in its data folder, wherever that is)."""
    import app_paths
    return str(app_paths.data_dir() / "browser" / "profile").lower()


def _browser_pids() -> set[int]:
    """Process ids of the assistant's own Edge (found by its separate profile folder)."""
    try:
        import win32com.client
        wmi = win32com.client.GetObject("winmgmts:")
        procs = wmi.ExecQuery("SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='msedge.exe'")
        return {int(p.ProcessId) for p in procs
                if p.CommandLine and _profile_mark() in p.CommandLine.lower()
                and "--type=" not in p.CommandLine}
    except Exception as exc:  # noqa: BLE001
        log.debug("Could not list Edge processes: %s", exc)
        return set()


def bring_browser_to_front() -> bool:
    import pythoncom
    pythoncom.CoInitialize()
    pids = _browser_pids()
    if not pids:
        return False
    found: list[int] = []

    def visit(hwnd, _):
        # Check the process FIRST: reading the title of one of our own windows from this
        # thread could freeze the app (see winfocus.py).
        if win32process.GetWindowThreadProcessId(hwnd)[1] in pids:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
                found.append(hwnd)
        return True

    win32gui.EnumWindows(visit, None)
    if found:
        show_on_top(found[0])
    return bool(found)


def show_on_top(hwnd: int) -> None:
    """Put a window on top so you can SEE it. Windows often refuses to give focus to a window
    from a background app, but lifting it above the others ("topmost, then normal") is allowed."""
    import win32con
    try:
        if win32gui.IsIconic(hwnd):                   # minimised: restore it (maximised)
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
        win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
    except Exception as exc:  # noqa: BLE001
        log.debug("Could not lift window %s: %s", hwnd, exc)
    winfocus.bring_to_front(hwnd)                     # focus too, if Windows allows it
