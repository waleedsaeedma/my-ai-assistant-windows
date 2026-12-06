"""Read the Windows look: light or dark mode, and the accent colour.

Windows stores both in the registry. The bar checks them every few seconds,
so it changes along when you change your Windows settings.
"""

from __future__ import annotations

import winreg
from dataclasses import dataclass

_PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_DWM = r"Software\Microsoft\Windows\DWM"
_DEFAULT_ACCENT = "#0078d7"   # Windows 10 default accent


@dataclass(frozen=True)
class Theme:
    mode: str      # "light" or "dark"
    accent: str    # like "#0078d7"


def _read_dword(path: str, name: str) -> int | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            value, _ = winreg.QueryValueEx(key, name)
            return int(value)
    except OSError:
        return None


def _accent() -> str:
    # AccentColor is stored as 0xAABBGGRR (alpha, blue, green, red).
    abgr = _read_dword(_DWM, "AccentColor")
    if abgr is None:
        return _DEFAULT_ACCENT
    r, g, b = abgr & 0xFF, (abgr >> 8) & 0xFF, (abgr >> 16) & 0xFF
    return f"#{r:02x}{g:02x}{b:02x}"


def current_theme() -> Theme:
    light = _read_dword(_PERSONALIZE, "AppsUseLightTheme")
    mode = "dark" if light == 0 else "light"
    return Theme(mode=mode, accent=_accent())


if __name__ == "__main__":
    print(current_theme())
