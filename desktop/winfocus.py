"""Small Windows helpers for the pop-up bar window.

- bring_to_front: Windows normally stops background apps from jumping in front
  ("focus stealing protection"). Since you pressed the hotkey, we're allowed to;
  this uses the standard workaround to make it reliable.
- hide_from_taskbar: the bar should not show a button on the taskbar.
- single_instance: stop a second copy of the assistant from starting.
"""

from __future__ import annotations

import ctypes
import logging

import win32api
import win32con
import win32event
import win32gui
import winerror

log = logging.getLogger("assistant.winfocus")
_user32 = ctypes.windll.user32
_mutex = None  # kept alive for the whole run


def is_running(name: str = "MyAIAssistant.SingleInstance") -> bool:
    """Is a copy running? (Only looks; unlike single_instance() it never takes the lock.)"""
    import ctypes
    k32 = ctypes.windll.kernel32
    k32.OpenMutexW.restype = ctypes.c_void_p
    handle = k32.OpenMutexW(0x00100000, False, name)          # SYNCHRONIZE
    if handle:
        k32.CloseHandle(ctypes.c_void_p(handle))
        return True
    return False


def single_instance(name: str = "MyAIAssistant.SingleInstance") -> bool:
    """True if this is the only running copy."""
    global _mutex
    _mutex = win32event.CreateMutex(None, False, name)
    return win32api.GetLastError() != winerror.ERROR_ALREADY_EXISTS


def find_window(title: str) -> int:
    return win32gui.FindWindow(None, title)


# NOTE: the window calls below go through ctypes on purpose. ctypes lets other Python threads
# run while Windows delivers the message to the window's own thread. (pywin32's versions keep
# Python's lock while waiting; when the window thread needs Python at that moment, both wait
# forever: that froze the app at start-up.)
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
_user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
_user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
_user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
_user32.GetForegroundWindow.restype = ctypes.c_void_p


def foreground_title() -> str:
    """Title of the window you're in (ctypes, so it can't freeze; see the note above)."""
    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
    return buf.value


def hide_from_taskbar(hwnd: int) -> None:
    style = _user32.GetWindowLongPtrW(hwnd, win32con.GWL_EXSTYLE)
    style = (style | win32con.WS_EX_TOOLWINDOW) & ~win32con.WS_EX_APPWINDOW
    _user32.SetWindowLongPtrW(hwnd, win32con.GWL_EXSTYLE, style)


def bring_to_front(hwnd: int) -> None:
    if not hwnd:
        return
    if _user32.SetForegroundWindow(hwnd):
        return
    # Blocked by focus-stealing protection: the standard workaround.
    try:
        fg = _user32.GetForegroundWindow()
        fg_thread = _user32.GetWindowThreadProcessId(fg, None) if fg else 0
        our_thread = _user32.GetWindowThreadProcessId(hwnd, None)
        if fg_thread and fg_thread != our_thread:
            _user32.AttachThreadInput(fg_thread, our_thread, True)
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
        if fg_thread and fg_thread != our_thread:
            _user32.AttachThreadInput(fg_thread, our_thread, False)
    except Exception as exc:  # noqa: BLE001
        log.debug("bring_to_front failed: %s", exc)
