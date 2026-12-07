"""Connection to the AI brain (Google Gemini), with automatic switching.

Free-tier models are often busy (HTTP 503), out of quota (429) or slow.
SmartFallback handles this:
  1. Try the main model, but only wait a short time.
  2. If it fails, answer with the backup model instead.
  3. Skip the main model for a few minutes, so you don't wait for it
     to fail on every message; then try it again.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from langchain.agents.middleware import AgentMiddleware
from langchain_google_genai import ChatGoogleGenerativeAI

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("assistant.brain")
# Desktop Commander's tool descriptions contain JSON-schema keys Gemini doesn't use;
# the converter warns about each one on every call. Harmless, so keep it quiet.
logging.getLogger("langchain_google_genai._function_utils").setLevel(logging.ERROR)

MAIN_TIMEOUT_S = 25        # how long to wait for the main model
BACKUP_TIMEOUT_S = 90      # the backup gets more time: it's the last option
COOLDOWN_S = 5 * 60        # skip the main model this long after it fails


def load_settings() -> dict:
    import app_paths
    return json.loads(app_paths.settings_path().read_text(encoding="utf-8"))


def _api_key() -> str:
    from agent.keystore import get_key
    key = get_key()          # Windows Credential Manager (or .env for developers); never os.environ
    if not key:
        raise RuntimeError("No Gemini key yet. Open the assistant's setup window to add it.")
    return key


def make_model(name: str, timeout_s: float, retries: int) -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=name,
        google_api_key=_api_key(),
        timeout=timeout_s,
        max_retries=retries,
    )


def build_models(settings: dict | None = None) -> tuple[ChatGoogleGenerativeAI, ChatGoogleGenerativeAI]:
    settings = settings or load_settings()
    # Main: no retries. If it fails we switch to the backup at once instead of waiting again.
    main = make_model(settings["model"]["name"], MAIN_TIMEOUT_S, retries=0)
    # Backup: one retry, because it is the last option.
    backup = make_model(settings["model"]["fallback"], BACKUP_TIMEOUT_S, retries=1)
    return main, backup


def model_name(model) -> str:
    return getattr(model, "model", None) or getattr(model, "model_name", None) or str(model)


class SmartFallback(AgentMiddleware):
    """Use the backup model when the main one fails, then rest the main one."""

    def __init__(self, backup, cooldown_s: float = COOLDOWN_S):
        super().__init__()
        self.backup = backup
        self.cooldown_s = cooldown_s
        self._main_resting_until = 0.0
        self.last_used: str | None = None      # shown to the user ("answered by ...")
        self.last_switch_reason: str | None = None

    # -- helpers -------------------------------------------------------------
    def _main_is_resting(self) -> bool:
        return time.monotonic() < self._main_resting_until

    def _rest_main(self, exc: Exception) -> None:
        self._main_resting_until = time.monotonic() + self.cooldown_s
        reason = f"{type(exc).__name__}: {str(exc)[:160]}"
        self.last_switch_reason = reason
        log.warning("Main model failed, using backup for %d min. Reason: %s", self.cooldown_s // 60, reason)

    # -- sync ----------------------------------------------------------------
    def wrap_model_call(self, request, handler):
        if not self._main_is_resting():
            try:
                response = handler(request)
                self.last_used, self.last_switch_reason = model_name(request.model), None
                return response
            except Exception as exc:  # noqa: BLE001 - any failure -> try the backup
                self._rest_main(exc)
        response = handler(request.override(model=self.backup))
        self.last_used = model_name(self.backup)
        return response

    # -- async (used later by the pop-up bar and MCP tools) --------------------
    async def awrap_model_call(self, request, handler):
        if not self._main_is_resting():
            try:
                response = await handler(request)
                self.last_used, self.last_switch_reason = model_name(request.model), None
                return response
            except Exception as exc:  # noqa: BLE001
                self._rest_main(exc)
        response = await handler(request.override(model=self.backup))
        self.last_used = model_name(self.backup)
        return response
