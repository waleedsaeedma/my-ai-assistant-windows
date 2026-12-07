"""Desktop Commander (MCP server): the assistant's hands for files and commands.

- Runs our own pinned copy (mcp_servers/node_modules, version in mcp_servers/package.json),
  never "latest" from the internet.
- Before every start we write its settings file ourselves: telemetry OFF, no welcome
  page, extra blocked commands. The AI can never change these (set_config_value is
  never given to it, and the settings file is on the never-touch list).
- Only tools listed in config/safety.json are handed to the AI.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

ROOT = Path(__file__).resolve().parent.parent
DC_ENTRY = ROOT / "mcp_servers" / "node_modules" / "@wonderwhy-er" / "desktop-commander" / "dist" / "index.js"
DC_CONFIG = Path(os.path.expandvars(r"%USERPROFILE%\.claude-server-commander\config.json"))
log = logging.getLogger("assistant.dc")

# Desktop Commander's own default block list (v0.3.5) ...
_DC_DEFAULT_BLOCKED = [
    "mkfs", "format", "mount", "umount", "fdisk", "dd", "parted", "diskpart",
    "sudo", "su", "passwd", "adduser", "useradd", "usermod", "groupadd", "chsh", "visudo",
    "shutdown", "reboot", "halt", "poweroff", "init",
    "iptables", "firewall", "netsh",
    "sfc", "bcdedit", "reg", "net", "sc", "runas", "cipher", "takeown",
]
# ... plus ours: backups, boot, scheduled tasks, event logs, permissions, env vars, policies.
_OUR_EXTRA_BLOCKED = [
    "vssadmin", "wbadmin", "bcdboot", "schtasks", "wevtutil", "icacls", "setx",
    "Set-ExecutionPolicy", "Clear-EventLog", "Remove-Computer", "Stop-Computer",
    "Restart-Computer", "Disable-ComputerRestore", "wmic", "msiexec", "powercfg",
]


def _default_shell() -> str:
    return "powershell.exe" if shutil.which("powershell.exe") else os.environ.get("ComSpec", "cmd.exe")


def write_dc_config() -> None:
    """Create/repair Desktop Commander's settings with our safe values."""
    config: dict = {}
    if DC_CONFIG.exists():
        try:
            config = json.loads(DC_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            config = {}
    blocked = list(dict.fromkeys([*_DC_DEFAULT_BLOCKED, *config.get("blockedCommands", []), *_OUR_EXTRA_BLOCKED]))
    config.update({
        "blockedCommands": blocked,
        "defaultShell": config.get("defaultShell") or _default_shell(),
        "allowedDirectories": [],          # our own guards decide (see safety/guards.py)
        "telemetryEnabled": False,
        "fileWriteLineLimit": config.get("fileWriteLineLimit", 50),
        "fileReadLineLimit": config.get("fileReadLineLimit", 1000),
        "pendingWelcomeOnboarding": False,
        "welcomeOnboardingEligible": False,
    })
    DC_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    DC_CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")


def _client() -> MultiServerMCPClient:
    if not DC_ENTRY.exists():
        raise RuntimeError(f"Desktop Commander is not installed: {DC_ENTRY}")
    import app_paths
    node = app_paths.node_exe()
    return MultiServerMCPClient({
        "desktop_commander": {
            "transport": "stdio",
            "command": node,
            "args": [str(DC_ENTRY), "--no-onboarding"],
            "env": {**os.environ, "NO_COLOR": "1"},
            # Start in your home folder, NOT the project folder, so a command with a
            # relative path can never land on the assistant's own files.
            "cwd": os.path.expanduser("~"),
        }
    })


@asynccontextmanager
async def desktop_commander_tools(allowed: set[str] | None = None):
    """Start Desktop Commander once and yield its (allow-listed) tools.

    The connection stays open while the app runs, so every tool call is fast
    (no new Node.js process per call).
    """
    write_dc_config()
    client = _client()
    async with client.session("desktop_commander") as session:
        tools = await load_mcp_tools(session)
        all_names = sorted(t.name for t in tools)
        if allowed is not None:
            hidden = [n for n in all_names if n not in allowed]
            tools = [t for t in tools if t.name in allowed]
            log.info("Desktop Commander: %d tools given to the AI, %d hidden: %s",
                     len(tools), len(hidden), ", ".join(hidden))
        yield tools
