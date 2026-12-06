"""Talk to the running assistant from a second start (shortcut, right-click menu).

If the assistant already runs, starting it again just sends it a short message
("show the bar", "ask about this folder") through a local Windows pipe, then quits.
- Only a few fixed commands exist; anything else is ignored.
- The pipe needs a secret key from your data folder (which the AI can't touch).
- Messages are plain JSON (no pickle), so a message can't run code.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
from multiprocessing.connection import Client, Listener
from pathlib import Path
from typing import Callable

log = logging.getLogger("assistant.ipc")
ADDRESS = r"\\.\pipe\MyAIAssistant-" + "".join(c for c in os.environ.get("USERNAME", "user") if c.isalnum())
COMMANDS = {"show", "ask_folder", "home", "quit"}


def _key(data_folder: Path) -> bytes:
    path = data_folder / "ipc.key"
    if not path.exists():
        data_folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(32))
    return path.read_bytes()


def send(data_folder: Path, cmd: str, arg: str = "", address: str = ADDRESS) -> bool:
    """True if the running assistant got the message."""
    try:
        with Client(address, family="AF_PIPE", authkey=_key(data_folder)) as conn:
            conn.send_bytes(json.dumps({"cmd": cmd, "arg": arg}).encode("utf-8"))
            return conn.recv_bytes(1024) == b"ok"
    except Exception:  # noqa: BLE001 - not running (or not ready yet)
        return False


class Server:
    def __init__(self, data_folder: Path, handler: Callable[[str, str], None], address: str = ADDRESS):
        self._handler = handler
        self._listener = Listener(address, family="AF_PIPE", authkey=_key(data_folder))
        threading.Thread(target=self._loop, daemon=True, name="ipc").start()

    def _loop(self) -> None:
        while True:
            try:
                conn = self._listener.accept()
            except OSError:
                return                               # closed
            except Exception:  # noqa: BLE001 - wrong key etc.
                log.warning("Rejected a message on the assistant's pipe")
                continue
            try:
                with conn:
                    msg = json.loads(conn.recv_bytes(4096).decode("utf-8"))
                    cmd, arg = str(msg.get("cmd", "")), str(msg.get("arg", ""))[:1000]
                    conn.send_bytes(b"ok" if cmd in COMMANDS else b"unknown")
                if cmd in COMMANDS:
                    threading.Thread(target=self._handler, args=(cmd, arg), daemon=True).start()
            except Exception:  # noqa: BLE001
                log.exception("Bad message on the assistant's pipe")

    def close(self) -> None:
        try:
            self._listener.close()
        except Exception:  # noqa: BLE001
            pass
