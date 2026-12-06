"""The visible browser (Playwright MCP server, Microsoft Edge).

- Our own pinned copy (mcp_servers/package.json), never "latest" from the internet.
- A SEPARATE, clean Edge profile in %LOCALAPPDATA%\\MyAgent\\browser\\profile: none of
  your own logins, passwords or history (you chose option A). That folder is on the
  never-touch list, so the file tools can't read its cookies.
- You can watch it: the window is visible, a drawn pointer shows where it moves and
  clicks (browser_pointer.js), every step is slowed down, and text is typed letter
  by letter.
- Edge's own downloads are OFF: a download only happens through the download_file
  tool, after you approve it.
- Tools that web pages offer themselves (WebMCP) are OFF: a web page can never give
  the AI new tools. Running JavaScript, uploading files etc. are never handed to the AI
  (config/safety.json decides which tools it gets).
- Closes itself after 10 minutes without use (saves memory); the next use reopens it.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_core.tools import StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

ROOT = Path(__file__).resolve().parent.parent
PW_ENTRY = ROOT / "mcp_servers" / "node_modules" / "@playwright" / "mcp" / "cli.js"
POINTER_JS = Path(__file__).resolve().parent / "browser_pointer.js"
BROWSER_DIR = Path(os.path.expandvars(r"%LOCALAPPDATA%\MyAgent\browser"))
log = logging.getLogger("assistant.browser")

SLOW_MO_MS = 350          # pause before each browser step, so you can follow it
IDLE_CLOSE_MS = 10 * 60 * 1000


def write_browser_config(profile: str = "profile") -> Path:
    work = BROWSER_DIR / "work"            # the only folder the browser server may use for files
    work.mkdir(parents=True, exist_ok=True)
    (BROWSER_DIR / profile).mkdir(parents=True, exist_ok=True)
    config = {
        "browser": {
            "browserName": "chromium",
            "userDataDir": str(BROWSER_DIR / profile),
            "launchOptions": {
                "channel": "msedge",
                "headless": False,
                "slowMo": SLOW_MO_MS,
                "args": ["--start-maximized", "--no-first-run", "--no-default-browser-check"],
            },
            "contextOptions": {"viewport": None, "acceptDownloads": False},
            "initScript": [str(POINTER_JS)],
        },
        "webmcp": False,
        "ignoreRoots": True,
        "allowUnrestrictedFileAccess": False,
        "outputDir": str(work),
        "codegen": "none",
        "snapshot": {"mode": "none"},              # we add the outline ourselves (see _wrap)
        "imageResponses": "allow",
        "console": {"level": "error"},
        "timeouts": {"idle": IDLE_CLOSE_MS, "action": 8000, "navigation": 45000},
        "redactUrlParams": ["access_token", "id_token", "code", "token", "session", "sid", "auth"],
        "network": {"blockedOrigins": ["http://localhost:*", "https://localhost:*",
                                       "http://127.0.0.1:*", "https://127.0.0.1:*"]},
    }
    path = BROWSER_DIR / f"config-{profile}.json"
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def _client(config: Path) -> MultiServerMCPClient:
    if not PW_ENTRY.exists():
        raise RuntimeError(f"Playwright MCP is not installed: {PW_ENTRY}")
    return MultiServerMCPClient({
        "browser": {
            "transport": "stdio",
            "command": shutil.which("node") or "node",
            "args": [str(PW_ENTRY), "--config", str(config)],
            "env": {**os.environ, "NO_COLOR": "1", "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD": "1"},
            "cwd": str(BROWSER_DIR / "work"),
        }
    })


# After these steps the AI needs to see the page again (to get fresh element refs).
_SEE_AFTER = {"browser_navigate", "browser_navigate_back", "browser_click", "browser_type",
              "browser_fill_form", "browser_select_option", "browser_press_key", "browser_hover",
              "browser_drag", "browser_handle_dialog", "browser_tabs", "browser_wait_for"}


def _blocks(content) -> list:
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    return list(content or [])


def _wrap(tool: StructuredTool, snapshot: StructuredTool | None) -> StructuredTool:
    """- browser_type always types letter by letter, so you can see it happen.
    - After an action, the page outline (snapshot) is added to the result right away:
      this browser version would otherwise save it to a file, and it saves the AI a step."""
    original = tool.coroutine

    async def run(**kwargs):
        if tool.name == "browser_type":
            kwargs["slowly"] = True
        result = await original(**kwargs)
        if snapshot is None or tool.name not in _SEE_AFTER:
            return result
        content, artifact = result if isinstance(result, tuple) else (result, None)
        if tool.name == "browser_tabs" and kwargs.get("action") == "list":
            return result
        try:
            snap = await snapshot.coroutine()
            snap_content = snap[0] if isinstance(snap, tuple) else snap
            content = _blocks(content) + [{"type": "text", "text": "\n### Page now"}] + _blocks(snap_content)
        except Exception as exc:  # noqa: BLE001 - the action itself worked; the AI can call browser_snapshot
            log.debug("Snapshot after %s failed: %s", tool.name, exc)
        return (content, artifact) if isinstance(result, tuple) else content

    return StructuredTool(name=tool.name, description=tool.description, args_schema=tool.args_schema,
                          coroutine=run, response_format=tool.response_format, metadata=tool.metadata,
                          handle_tool_error=tool.handle_tool_error,          # errors go back to the AI,
                          handle_validation_error=tool.handle_validation_error)  # they don't crash the answer


@asynccontextmanager
async def browser_tools(allowed: set[str] | None = None, profile: str = "profile"):
    """Start the browser server once and yield its allow-listed tools.
    Edge itself only opens when the AI first uses a browser tool.
    profile: tests use their own profile, so they can run while the assistant is open."""
    client = _client(write_browser_config(profile))
    async with client.session("browser") as session:
        tools = await load_mcp_tools(session)
        names = sorted(t.name for t in tools)
        if allowed is not None:
            hidden = [n for n in names if n not in allowed]
            tools = [t for t in tools if t.name in allowed]
            log.info("Browser: %d tools given to the AI, %d hidden: %s", len(tools), len(hidden), ", ".join(hidden))
        snapshot = next((t for t in tools if t.name == "browser_snapshot"), None)
        yield [_wrap(t, snapshot) if t.name in _SEE_AFTER else t for t in tools]
