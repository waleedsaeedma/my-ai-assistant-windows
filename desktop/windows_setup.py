"""Put My AI Assistant into Windows, and take it out again.

- Start with Windows: one value in HKCU\\...\\CurrentVersion\\Run (starts quietly in the tray).
- Shortcuts: "My AI Assistant" in the Start menu (and once on the desktop), with our icon.
- Right-click menu on folders: My AI Assistant > Ask about this folder / Make private / Never touch.

Everything is for YOUR user only (HKCU and your own Start menu): no admin rights needed.
remove_all() (or: main.py --uninstall) removes all of it again.
"""

from __future__ import annotations

import logging
import os
import winreg
from pathlib import Path

log = logging.getLogger("assistant.windows")

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "My AI Assistant"
AUMID = "MyAIAssistant.App"          # same id as the reminders, so Windows groups them
ICON = ROOT / "ui" / "icon.ico"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "MyAIAssistant"
MENU_KEY = r"Software\Classes\Directory\shell\MyAIAssistant"
HKCU = winreg.HKEY_CURRENT_USER

# Right-click menu entries: (key name, text, main.py option). Key names keep the order.
MENU_ITEMS = (
    ("1ask", "Ask about this folder", "--ask-folder"),
    ("2private", "Make private (ask me before reading)", "--private"),
    ("3never", "Never touch this folder", "--never-touch"),
)


def pythonw() -> Path:
    """pythonw.exe (no black terminal window) next to the Python running us:
    the venv's for developers, the bundled one when installed."""
    import sys
    here = Path(sys.executable).with_name("pythonw.exe")
    return here if here.exists() else ROOT / ".venv" / "Scripts" / "pythonw.exe"


def command(options: str = "") -> str:
    return f'"{pythonw()}" "{ROOT / "main.py"}"' + (f" {options}" if options else "")


# ------------------------------------------------------------------ start with Windows
def set_autostart(on: bool, value: str = RUN_VALUE) -> None:
    with winreg.CreateKeyEx(HKCU, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, value, 0, winreg.REG_SZ, command("--background"))
        else:
            try:
                winreg.DeleteValue(key, value)
            except FileNotFoundError:
                pass


def autostart_on(value: str = RUN_VALUE) -> bool:
    try:
        with winreg.OpenKey(HKCU, RUN_KEY) as key:
            winreg.QueryValueEx(key, value)
            return True
    except OSError:
        return False


# ------------------------------------------------------------------ folder right-click menu
def _delete_tree(path: str) -> None:
    try:
        with winreg.OpenKey(HKCU, path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                except OSError:
                    break
                _delete_tree(f"{path}\\{child}")
        winreg.DeleteKey(HKCU, path)
    except FileNotFoundError:
        pass


def set_folder_menu(on: bool, key_path: str = MENU_KEY) -> None:
    _delete_tree(key_path)
    if not on:
        return
    with winreg.CreateKeyEx(HKCU, key_path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "MUIVerb", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, str(ICON))
        winreg.SetValueEx(key, "SubCommands", 0, winreg.REG_SZ, "")    # "" = use the shell\ sub-keys
    for name, text, option in MENU_ITEMS:
        with winreg.CreateKeyEx(HKCU, rf"{key_path}\shell\{name}", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "MUIVerb", 0, winreg.REG_SZ, text)
        with winreg.CreateKeyEx(HKCU, rf"{key_path}\shell\{name}\command", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command(f'{option} "%1"'))


def folder_menu_on(key_path: str = MENU_KEY) -> bool:
    try:
        winreg.OpenKey(HKCU, key_path).Close()
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ shortcuts
def start_menu_shortcut() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / f"{APP_NAME}.lnk"


def desktop_shortcut() -> Path:
    from win32com.shell import shell, shellcon
    return Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0)) / f"{APP_NAME}.lnk"


def make_shortcut(lnk: Path, aumid: str = AUMID) -> None:
    """A normal Windows shortcut that starts the assistant, with our icon. It also carries the
    app id, so the taskbar and notifications show "My AI Assistant" with this icon."""
    import pythoncom
    from win32com.propsys import propsys, pscon
    from win32com.shell import shell

    link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                      shell.IID_IShellLink)
    link.SetPath(str(pythonw()))
    link.SetArguments(f'"{ROOT / "main.py"}"')
    link.SetWorkingDirectory(str(ROOT))
    link.SetIconLocation(str(ICON), 0)
    link.SetDescription("Your personal AI assistant (Alt+A)")
    store = link.QueryInterface(propsys.IID_IPropertyStore)
    store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(aumid, pythoncom.VT_LPWSTR))
    store.Commit()
    lnk.parent.mkdir(parents=True, exist_ok=True)
    link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(lnk), 0)


def shortcut_app_id(lnk: Path) -> str:
    """Read the app id back from a shortcut (for the tests)."""
    from win32com.propsys import propsys, pscon
    store = propsys.SHGetPropertyStoreFromParsingName(str(lnk))
    return str(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or "")


# ------------------------------------------------------------------ all together
def sync(settings: dict, data_folder: Path) -> None:
    """Called at every start: keeps Windows in line with your settings (and with the
    project's current folder, in case it moved)."""
    steps = (
        ("start with Windows", lambda: set_autostart(bool(settings.get("start_with_windows", True)))),
        ("folder right-click menu", lambda: set_folder_menu(bool(settings.get("folder_right_click_menu", True)))),
        ("Start menu shortcut", lambda: make_shortcut(start_menu_shortcut())),
    )
    for name, step in steps:
        try:
            step()
        except Exception:  # noqa: BLE001
            log.exception("Could not set up %s", name)
    # The desktop shortcut is made only once: if you delete it, it stays deleted.
    # (If it exists, it is refreshed, e.g. for a new icon.)
    marker = data_folder / "desktop_shortcut_made"
    try:
        if not marker.exists() or desktop_shortcut().exists():
            make_shortcut(desktop_shortcut())
            marker.write_text("1", encoding="utf-8")
    except Exception:  # noqa: BLE001
        log.exception("Could not make the desktop shortcut")
    refresh_icons()


def refresh_icons() -> None:
    """Tell Explorer that icons changed (so shortcuts show a new icon without a restart)."""
    try:
        from win32com.shell import shell, shellcon
        shell.SHChangeNotify(shellcon.SHCNE_ASSOCCHANGED, shellcon.SHCNF_IDLIST, None, None)
    except Exception:  # noqa: BLE001
        pass


def remove_all() -> list[str]:
    """Take the assistant out of Windows (your settings, chats and tasks stay)."""
    done = []
    set_autostart(False)
    done.append("start with Windows: off")
    set_folder_menu(False)
    done.append("folder right-click menu: removed")
    for lnk in (start_menu_shortcut(), desktop_shortcut()):
        if lnk.exists():
            lnk.unlink()
            done.append(f"removed {lnk}")
    return done
