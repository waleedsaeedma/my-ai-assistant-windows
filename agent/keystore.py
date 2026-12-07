"""Your Gemini key, kept safe in Windows Credential Manager.

- The setup window saves it there (encrypted by Windows with your login; only your user can read it).
- Developers can also use a .env file in the project folder (GOOGLE_API_KEY=...).
- The key is handed straight to the Gemini client. It is never put in the program's environment
  (so programs the assistant starts can't see it), never logged and never shown in full.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = "MyAIAssistant:GeminiAPIKey"
PLACEHOLDER = "paste-your-key-here"


def _from_env_file() -> str:
    env = ROOT / ".env"
    if not env.exists() or os.environ.get("MYAI_IGNORE_ENV_FILE"):   # (tests: act like a new user)
        return ""
    from dotenv import dotenv_values
    key = str(dotenv_values(env).get("GOOGLE_API_KEY") or "").strip()
    return "" if key == PLACEHOLDER else key


def _from_windows() -> str:
    try:
        import win32cred
        cred = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC, 0)
    except Exception:  # noqa: BLE001 - not saved yet
        return ""
    blob = cred.get("CredentialBlob") or b""
    return (blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)).strip()


def get_key() -> str:
    """The key, or "" if there is none yet."""
    return _from_env_file() or _from_windows()


def save_key(key: str) -> None:
    import win32cred
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC,
        "TargetName": TARGET,
        "UserName": "Gemini API key",
        "CredentialBlob": key.strip(),
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        "Comment": "Used by My AI Assistant to talk to Google Gemini.",
    }, 0)


def delete_key() -> None:
    try:
        import win32cred
        win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC, 0)
    except Exception:  # noqa: BLE001
        pass


def masked(key: str) -> str:
    return f"••••{key[-4:]}" if len(key) >= 8 else ("••••" if key else "")


def check_key(key: str) -> tuple[bool, str]:
    """Ask Google whether the key works (lists the models: costs no quota)."""
    key = key.strip()
    if not key or key == PLACEHOLDER:
        return False, "Please paste your key."
    # (Google has more than one key format, so only the shape is checked here; Google decides.)
    if not 20 <= len(key) <= 200 or not all(c.isalnum() or c in "-_." for c in key):
        return False, "That doesn't look like a Gemini key. Copy it again with the copy button in AI Studio."
    try:
        from google import genai
        client = genai.Client(api_key=key)      # (keep it: the list is fetched page by page)
        names = [m.name for m in client.models.list()]
    except Exception as exc:  # noqa: BLE001
        text = str(exc)
        if "API_KEY_INVALID" in text or "API key not valid" in text or "400" in text[:20]:
            return False, "Google says this key is not valid. Copy it again from Google AI Studio."
        if "PERMISSION_DENIED" in text or "403" in text[:20]:
            return False, "This key isn't allowed to use Gemini. Make a new key in Google AI Studio."
        return False, f"Couldn't reach Google (internet?): {type(exc).__name__}"
    if not any("gemini" in n for n in names):
        return False, "The key works, but no Gemini models are available for it."
    return True, "The key works."
