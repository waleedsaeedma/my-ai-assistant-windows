"""Phase 0 setup check for My AI Assistant.

Checks: Python version, installed packages, your Gemini key (never printed),
which Gemini models the key can use, one tiny test message, and the data folder.

Run:  .venv\\Scripts\\python.exe scripts\\check_setup.py
"""

import importlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OK, BAD, WARN = "[ OK ]", "[FAIL]", "[WARN]"

PACKAGES = {
    "langchain": "langchain", "langgraph": "langgraph",
    "langchain-google-genai": "langchain_google_genai",
    "langchain-mcp-adapters": "langchain_mcp_adapters",
    "python-dotenv": "dotenv", "pywebview": "webview", "pystray": "pystray",
    "Pillow": "PIL", "keyboard": "keyboard", "windows-toasts": "windows_toasts",
    "pywin32": "win32com", "watchdog": "watchdog", "sounddevice": "sounddevice",
    "numpy": "numpy", "pyttsx3": "pyttsx3", "ddgs": "ddgs", "httpx": "httpx",
    "beautifulsoup4": "bs4", "pypdf": "pypdf", "python-docx": "docx",
}


def check_python() -> bool:
    v = sys.version_info
    print(f"{OK} Python {v.major}.{v.minor}.{v.micro}")
    return True


def check_packages() -> bool:
    missing = []
    for name, module in PACKAGES.items():
        try:
            importlib.import_module(module)
        except Exception as exc:  # noqa: BLE001 - report any import problem
            missing.append(f"{name} ({type(exc).__name__}: {exc})")
    if missing:
        print(f"{BAD} Packages that failed to load:")
        for m in missing:
            print(f"        - {m}")
        return False
    print(f"{OK} All {len(PACKAGES)} packages load")
    return True


def load_settings() -> dict:
    import app_paths
    app_paths.ensure_config()
    return json.loads(app_paths.settings_path().read_text(encoding="utf-8"))


def check_key_and_models(settings: dict) -> bool:
    import httpx
    from agent import keystore

    key = keystore.get_key()
    if not key:
        print(f"{BAD} No Gemini key yet. Start the assistant and paste it in the setup window "
              "(developers: or put GOOGLE_API_KEY=... in .env).")
        return False
    where = ".env" if keystore._from_env_file() else "Windows Credential Manager"
    print(f"{OK} Gemini key found in {where} ({len(key)} characters, not shown)")

    base = "https://generativelanguage.googleapis.com/v1beta"
    headers = {"x-goog-api-key": key}
    try:
        r = httpx.get(f"{base}/models", headers=headers, params={"pageSize": 1000}, timeout=30)
    except httpx.HTTPError as exc:
        print(f"{BAD} Could not reach Google ({exc}). Check your internet connection.")
        return False
    if r.status_code != 200:
        print(f"{BAD} Google rejected the key (HTTP {r.status_code}): {r.text[:300]}")
        return False

    models = [
        m["name"].removeprefix("models/")
        for m in r.json().get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
    ]
    flash = sorted(m for m in models if "flash" in m)
    print(f"{OK} Key works. {len(models)} chat models available; Flash models:")
    for m in flash:
        print(f"        - {m}")

    wanted = [settings["model"]["name"], settings["model"]["fallback"]]
    working = []
    for name in wanted:
        if name not in models:
            print(f"{WARN} Model '{name}' from settings.json is not in your list")
            continue
        body = {"contents": [{"parts": [{"text": "Reply with exactly: ready"}]}]}
        start = time.monotonic()
        try:
            t = httpx.post(f"{base}/models/{name}:generateContent", headers=headers, json=body, timeout=60)
        except httpx.HTTPError as exc:
            print(f"{WARN} {name}: no answer ({type(exc).__name__} after {time.monotonic() - start:.0f}s)")
            continue
        secs = time.monotonic() - start
        if t.status_code == 200:
            try:
                reply = t.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            except (KeyError, IndexError):
                reply = "(no text)"
            print(f"{OK} Test message to {name}: '{reply}' ({secs:.1f}s)")
            working.append(name)
        elif t.status_code == 429:
            print(f"{WARN} {name}: free limit reached or not on the free tier (HTTP 429)")
        elif t.status_code == 503:
            print(f"{WARN} {name}: busy right now (HTTP 503, high demand; usually temporary)")
        else:
            print(f"{WARN} {name}: HTTP {t.status_code}: {t.text[:200]}")

    if not working:
        print(f"{BAD} Neither the main model nor the fallback answered.")
        return False
    if len(working) < len(wanted):
        print(f"{OK} At least one model works; the assistant will switch to it automatically.")
    return True


def check_data_folder(settings: dict) -> bool:
    import app_paths
    data = app_paths.data_dir()
    for sub in ("", "logs", "backups"):
        (data / sub).mkdir(parents=True, exist_ok=True)
    print(f"{OK} Data folder ready: {data}")
    return True


def main() -> int:
    print("My AI Assistant: setup check\n")
    settings = load_settings()
    results = [
        check_python(),
        check_packages(),
        check_data_folder(settings),
        check_key_and_models(settings),
    ]
    print()
    if all(results):
        print("Everything is ready.")
        return 0
    print("Some checks need attention (see above).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
