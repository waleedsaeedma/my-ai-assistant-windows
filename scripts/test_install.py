"""Phase 10 checks: installed mode, settings after an update, the key store, built-in protection.

    .venv\\Scripts\\python.exe scripts\\test_install.py

Uses a temporary data folder and a TEST entry in Credential Manager (removed at the end).
Your real settings, safety rules and Gemini key are not touched.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="myai-test-"))
os.environ["MYAI_DATA_DIR"] = str(TMP / "data")

import app_paths  # noqa: E402
from agent import keystore  # noqa: E402

passed = failed = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global passed, failed
    passed, failed = passed + ok, failed + (not ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n        {detail}" if detail and not ok else ""))


# ---------------------------------------------------------------- paths
check("1. Data folder follows MYAI_DATA_DIR", app_paths.data_dir() == TMP / "data")
check("2. Developer mode: settings stay in the project's config folder",
      not app_paths.INSTALLED and app_paths.settings_path() == ROOT / "config" / "settings.json")

app_paths.INSTALLED = True                      # pretend we are installed
check("3. Installed: settings live in the data folder",
      app_paths.settings_path() == TMP / "data" / "config" / "settings.json")
app_paths.ensure_config()
check("4. First start: settings and safety rules are made from the defaults",
      app_paths.settings_path().exists() and app_paths.safety_path().exists())
example = json.loads((ROOT / "config" / "safety.example.json").read_text(encoding="utf-8"))
mine = json.loads(app_paths.safety_path().read_text(encoding="utf-8"))
check("5. ...and the safety rules equal the safe example", mine == example)

# ---------------------------------------------------------------- after an update
s = json.loads(app_paths.settings_path().read_text(encoding="utf-8"))
s["hotkey"] = "ctrl+shift+k"                    # the user's own choice
del s["morning_summary"]                        # "a setting that is new in the update"
app_paths._write(app_paths.settings_path(), s)
app_paths.ensure_config()
s = json.loads(app_paths.settings_path().read_text(encoding="utf-8"))
check("6. Update: new settings are added", "morning_summary" in s)
check("7. Update: your own settings are kept", s["hotkey"] == "ctrl+shift+k")

m = json.loads(app_paths.safety_path().read_text(encoding="utf-8"))
m["approval_levels"]["yellow"].remove("look_at_screen")          # "a tool that is new in the update"
m["approval_levels"]["red"].append("protect_folder")             # the user made one stricter
m["approval_levels"]["yellow"].remove("protect_folder")
m["never_touch"].remove("C:\\Windows")                            # (a loosened rule)
m["private_folders"] = ["D:\\My papers"]
app_paths._write(app_paths.safety_path(), m)
app_paths.ensure_config()
m = json.loads(app_paths.safety_path().read_text(encoding="utf-8"))
check("8. Update: a new tool gets its safe default level", "look_at_screen" in m["approval_levels"]["yellow"])
check("9. Update: a level you made stricter stays stricter",
      "protect_folder" in m["approval_levels"]["red"] and "protect_folder" not in m["approval_levels"]["yellow"])
check("10. Update: built-in protections come back, your private folders stay",
      "C:\\Windows" in m["never_touch"] and m["private_folders"] == ["D:\\My papers"])

# ---------------------------------------------------------------- built-in protection
from safety import guards  # noqa: E402

places = [guards._norm(p) for p in guards.built_in_places()]
check("11. The program folder (with its Python) and the data folder are always never-touch",
      guards._norm(str(ROOT.parent)) in places and guards._norm(str(TMP / "data")) in places, str(places))
example_text = (ROOT / "config" / "safety.example.json").read_text(encoding="utf-8")
check("12. No personal paths in the shipped safety rules (nothing on your Desktop)",
      "\\\\Desktop\\\\" not in example_text)
app_paths.INSTALLED = False

# ---------------------------------------------------------------- key store
keystore.TARGET = "MyAIAssistant:TEST-not-a-real-key"
try:
    keystore.save_key("  test-value-1234567890  ")
    check("13. A key is saved in Credential Manager and read back (trimmed)",
          keystore._from_windows() == "test-value-1234567890")
    keystore.save_key("second-value-0987654321")
    check("14. Saving again replaces it", keystore._from_windows() == "second-value-0987654321")
finally:
    keystore.delete_key()
check("15. Deleting removes it", keystore._from_windows() == "")
check("16. Shown masked, never in full", keystore.masked("abcdefgh12345678") == "••••5678"
      and keystore.masked("") == "")
check("17. Nonsense is refused before asking Google",
      not keystore.check_key("hello world")[0] and not keystore.check_key("")[0])
import agent.brain as brain  # noqa: E402
check("18. The key is never put in the environment", "GOOGLE_API_KEY" not in os.environ
      and "load_dotenv" not in Path(brain.__file__).read_text(encoding="utf-8"))

# ---------------------------------------------------------------- helpers
check("19. Node.js is found", Path(app_paths.node_exe()).name.lower() == "node.exe")
from desktop import windows_setup  # noqa: E402
check("20. Shortcuts start pythonw.exe (no black window)", windows_setup.pythonw().name.lower() == "pythonw.exe"
      and windows_setup.pythonw().exists())

import shutil  # noqa: E402
shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{passed}/{passed + failed} checks passed.")
sys.exit(0 if failed == 0 else 1)
