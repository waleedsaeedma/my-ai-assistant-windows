"""Build MyAIAssistant-Setup-<version>.exe: one file people download and double-click.

    .venv\\Scripts\\python.exe scripts\\build_installer.py

What goes in (build\\stage):
    python\\        the Python that runs the assistant (only the standard library) +
                   the packages from .venv (Lib\\site-packages)
    app\\           the program: the files tracked by git + installed.txt (= "installed mode")
    app\\node\\      node.exe, for the file and browser tools
    app\\mcp_servers the file and browser tools (with their node_modules)

Never in it: .env, config\\safety.json, chats, tasks, logs or any other personal file
(only git-tracked files are copied, and the build checks this again at the end).

Inno Setup (free, jrsoftware.org) makes the Setup.exe. If it isn't on this PC, the build
downloads it, checks its digital signature, and installs it for your user only.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import app_paths  # noqa: E402

BUILD = ROOT / "build"
STAGE = BUILD / "stage"
DIST = ROOT / "dist"
ISS = ROOT / "installer" / "installer.iss"
# Inno Setup 6 (the installer script uses its syntax), from the author's own GitHub releases
# (linked from jrsoftware.org/isdl.php). The signature is checked before it runs.
INNO_URL = "https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe"
INNO_DIR = Path.home() / "AppData" / "Local" / "Programs" / "Inno Setup 6"

# Parts of the standard library the assistant never uses (tests, IDLE, Tk, docs...).
STDLIB_SKIP = {"site-packages", "test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"}
# Files that must never be in the installer, whatever happens.
FORBIDDEN_NAMES = {".env", "safety.json", "ipc.key", "chats.db", "tasks.db"}


def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def size_mb(folder: Path) -> float:
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) / 1e6


# ------------------------------------------------------------------ stage
def stage_python() -> None:
    base = Path(sys.base_prefix)                       # the Python the venv was made from
    venv_site = Path(sys.prefix) / "Lib" / "site-packages"
    if base == Path(sys.prefix):
        sys.exit("Run this with the project's venv: .venv\\Scripts\\python.exe scripts\\build_installer.py")
    dest = STAGE / "python"
    step(f"Python {sys.version.split()[0]} from {base}")
    dest.mkdir(parents=True)
    for item in base.iterdir():
        if item.is_file() and item.suffix.lower() in (".exe", ".dll", ".txt"):
            shutil.copy2(item, dest / item.name)
    shutil.copytree(base / "DLLs", dest / "DLLs")
    shutil.copytree(base / "Lib", dest / "Lib",
                    ignore=lambda d, names: [n for n in names if Path(d) == base / "Lib" and n in STDLIB_SKIP])
    step(f"Packages from {venv_site}")
    shutil.copytree(venv_site, dest / "Lib" / "site-packages",
                    ignore=shutil.ignore_patterns("pip", "pip-*.dist-info"))
    print(f"   python: {size_mb(dest):.0f} MB")


def stage_app() -> None:
    step("The program (files git keeps; ignored files like .env and safety.json are left out)")
    files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, check=True,
                           text=True, encoding="utf-8").stdout.split("\0")
    dest = STAGE / "app"
    n = 0
    for rel in filter(None, files):
        src = ROOT / rel
        if rel.startswith(("scripts/test_", "docs/")) or not src.is_file():
            continue                                    # tests and screenshots aren't needed to run it
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        n += 1
    (dest / "installed.txt").write_text(
        f"My AI Assistant {app_paths.VERSION}, installed with Setup.exe.\n"
        "Your settings and data are in %LOCALAPPDATA%\\MyAgent (not here).\n", encoding="utf-8")
    print(f"   {n} files")

    step("Node.js and the file / browser tools")
    node = shutil.which("node")
    if not node:
        sys.exit("node.exe not found (install Node.js LTS first).")
    (dest / "node").mkdir()
    shutil.copy2(node, dest / "node" / "node.exe")
    modules = ROOT / "mcp_servers" / "node_modules"
    if not modules.is_dir():
        sys.exit("mcp_servers\\node_modules is missing: cd mcp_servers; npm ci --ignore-scripts")
    shutil.copytree(modules, dest / "mcp_servers" / "node_modules")
    print(f"   app: {size_mb(dest):.0f} MB")


def check_stage() -> None:
    step("Safety check: no personal files in the installer")
    bad = [p for p in STAGE.rglob("*") if p.name.lower() in FORBIDDEN_NAMES
           or p.suffix.lower() in (".db", ".log")]
    bad = [p for p in bad if "site-packages" not in p.parts and "node_modules" not in p.parts]
    if bad:
        sys.exit("STOP, personal files found:\n" + "\n".join(map(str, bad)))
    home = str(Path.home()).lower()
    for f in (STAGE / "app" / "config").glob("*.json"):
        if home in f.read_text(encoding="utf-8").lower():
            sys.exit(f"STOP, {f.name} contains your own user folder path")
    print("   clean")

    step("Does the bundled Python work?")
    py = STAGE / "python" / "python.exe"
    test = ("import sys, webview, pystray, win32cred, langchain, langgraph, langchain_google_genai, "
            "langchain_mcp_adapters, watchdog, windows_toasts, keyboard, sounddevice; "
            "assert 'site-packages' in webview.__file__ and sys.prefix.lower().endswith('python'); print('   ok')")
    subprocess.run([str(py), "-I", "-c", test], check=True)
    subprocess.run([str(STAGE / "app" / "node" / "node.exe"), "--version"], check=True)


# ------------------------------------------------------------------ Inno Setup
def find_iscc() -> Path | None:
    for folder in (INNO_DIR, Path(r"C:\Program Files (x86)\Inno Setup 6"), Path(r"C:\Program Files\Inno Setup 6")):
        if (folder / "ISCC.exe").exists():
            return folder / "ISCC.exe"
    return None


def install_inno() -> Path:
    step("Inno Setup is not installed: downloading it from jrsoftware.org")
    folder = BUILD / "download"                      # its own empty folder
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    exe = folder / "innosetup.exe"
    req = urllib.request.Request(INNO_URL, headers={"User-Agent": "installer-build"})
    with urllib.request.urlopen(req, timeout=120) as r, open(exe, "wb") as f:
        shutil.copyfileobj(r, f)
    # Only run it if Windows says it is signed by the Inno Setup publisher and not changed.
    # (jrsoftware.org/isdl.php: "digitally signed with Pyrsys B.V. as the publisher name")
    ps = (f"$s = Get-AuthenticodeSignature -LiteralPath '{exe}'; "
          "\"$($s.Status)|$($s.SignerCertificate.Subject)\"")
    status = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    print(f"   signature: {status}")
    if not status.startswith("Valid|") or "CN=Pyrsys B.V." not in status:
        sys.exit("STOP, the Inno Setup download is not signed as expected; not running it.")
    subprocess.run([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                    f"/DIR={INNO_DIR}"], check=True)
    iscc = find_iscc()
    if not iscc:
        sys.exit("Inno Setup was installed but ISCC.exe is not where expected.")
    return iscc


def compile_setup(iscc: Path) -> Path:
    step("Making the Setup.exe (compressing takes a while)")
    DIST.mkdir(exist_ok=True)
    subprocess.run([str(iscc), "/Q", f"/DAppVersion={app_paths.VERSION}", f"/DStage={STAGE}",
                    f"/DOutDir={DIST}", str(ISS)], check=True)
    out = DIST / f"MyAIAssistant-Setup-{app_paths.VERSION}.exe"
    print(f"   {out}  ({out.stat().st_size / 1e6:.0f} MB)")
    return out


def main() -> int:
    if "--compile-only" not in sys.argv:
        shutil.rmtree(STAGE, ignore_errors=True)
        stage_python()
        stage_app()
    check_stage()
    compile_setup(find_iscc() or install_inno())
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
