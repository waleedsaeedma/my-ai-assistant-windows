"""The guards: decide for every tool call whether it may run.

    allow  -> runs without asking          (green tools, normal files)
    ask    -> the user must approve first  (yellow/red tools, private files)
    block  -> never runs, even if approved (never-touch list, tricks, unknown tools)

Everything here runs ON THE LAPTOP. Private-file checks happen BEFORE anything is
sent to Gemini. The rules come from config/safety.json, which the AI cannot edit.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import app_paths  # noqa: E402

SAFETY_FILE = app_paths.safety_path()


def built_in_places() -> list[str]:
    """Always never-touch, wherever the assistant is installed: its own program folder
    and its data folder (settings, logs, backups, chats)."""
    program = ROOT.parent if app_paths.INSTALLED else ROOT    # installed: also its Python and Node
    return [str(program), str(app_paths.data_dir())]

# Which argument of each Desktop Commander tool holds a file path.
PATH_ARGS: dict[str, tuple[str, ...]] = {
    "read_file": ("path",),
    "read_multiple_files": ("paths",),
    "write_file": ("path",),
    "write_pdf": ("path", "outputPath"),
    "create_directory": ("path",),
    "list_directory": ("path",),
    "move_file": ("source", "destination"),
    "start_search": ("path",),
    "get_file_info": ("path",),
    "edit_block": ("file_path",),
    "save_outlook_draft": ("attachments",),
    "protect_folder": ("path",),
}
READS_CONTENT = {"read_file", "read_multiple_files"}
COMMAND_TOOLS = {"start_process": "command", "interact_with_process": "input"}

TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".html", ".htm", ".log", ".ini",
             ".cfg", ".conf", ".yaml", ".yml", ".toml", ".py", ".js", ".ts", ".css", ".sql",
             ".bat", ".ps1", ".sh", ".rtf", ".tex", ".eml", ".vcf", ".env"}
MAX_SCAN_BYTES = 3_000_000


# --------------------------------------------------------------------------- rules
@dataclass(frozen=True)
class Rules:
    never_touch: tuple[str, ...]
    private_folders: tuple[str, ...]
    keywords: tuple[str, ...]
    always_ask_ext: frozenset[str]
    ask_scanned_pdf: bool
    green: frozenset[str]
    yellow: frozenset[str]
    red: frozenset[str]
    never_given: frozenset[str]
    raw: dict = field(hash=False, compare=False, default_factory=dict)

    @property
    def allowed_tools(self) -> set[str]:
        return set(self.green | self.yellow | self.red) - set(self.never_given)


def _norm(path: str) -> str:
    """Full, real, lower-case path: resolves ~, %VARS%, .., junctions and short names."""
    expanded = os.path.expanduser(os.path.expandvars(path.strip().strip('"')))
    return os.path.normcase(os.path.realpath(expanded))


@lru_cache(maxsize=1)
def _load_rules(mtime: float) -> Rules:  # mtime: reload when safety.json changes
    data = json.loads(SAFETY_FILE.read_text(encoding="utf-8"))
    levels = data["approval_levels"]
    kws = [k.lower() for group in data["private_name_keywords"].values() for k in group]
    return Rules(
        never_touch=tuple(dict.fromkeys(_norm(p) for p in [*built_in_places(), *data["never_touch"]])),
        private_folders=tuple(_norm(p) for p in data.get("private_folders", [])),
        keywords=tuple(kws),
        always_ask_ext=frozenset(e.lower() for e in data.get("always_ask_extensions", [])),
        ask_scanned_pdf=bool(data.get("always_ask_scanned_pdf", True)),
        green=frozenset(levels["green"]), yellow=frozenset(levels["yellow"]), red=frozenset(levels["red"]),
        never_given=frozenset(data.get("never_given_to_ai", [])),
        raw=data,
    )


def rules() -> Rules:
    return _load_rules(SAFETY_FILE.stat().st_mtime)


def is_within(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


# --------------------------------------------------------------------------- verdict
@dataclass
class Verdict:
    action: str                       # "allow" | "ask" | "block"
    level: str = "green"              # "green" | "yellow" | "red" | "private"
    reasons: list[str] = field(default_factory=list)
    private: bool = False             # offer "Allow with numbers hidden"

    def escalate(self, action: str, level: str, reason: str) -> None:
        """Make the verdict stricter (never looser)."""
        action_rank = {"allow": 0, "ask": 1, "block": 2}
        level_rank = {"green": 0, "yellow": 1, "private": 2, "red": 3}
        if action_rank[action] > action_rank[self.action]:
            self.action = action
        if level_rank[level] > level_rank[self.level]:
            self.level = level
        if reason:
            self.reasons.append(reason)


# --------------------------------------------------------------------------- paths
def path_problem(raw: str) -> str | None:
    """A reason to block this path outright, or None."""
    p = raw.strip().strip('"')
    if not p:
        return "Empty path."
    # Network/device paths (\\server\share, \\?\C:\...) are not supported.
    if p.startswith(("\\\\", "//")):
        return f"Network or device paths are not allowed: {raw!r}."
    # "C:file" (no slash after the drive) means "relative to drive C's current folder".
    if re.match(r"^[a-zA-Z]:(?![\\/])", p):
        return f"Unsupported path form: {raw!r}. Use a full path like C:\\Users\\..."
    # A ':' anywhere except right after the drive letter = hidden data streams (file.txt:secret).
    if ":" in p[2:]:
        return f"Unsupported path form (extra ':'): {raw!r}."
    expanded = os.path.expanduser(os.path.expandvars(p))
    if not os.path.isabs(expanded):
        example = os.path.join(os.path.expanduser("~"), "Documents", "...")
        return f"Relative path {raw!r} is not allowed. Use the full path (e.g. {example})."
    n = _norm(p)
    for root in rules().never_touch:
        if is_within(n, root):
            return f"{raw} is in a protected location (never-touch list)."
    return None


def _tokens(name: str) -> list[str]:
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)            # camelCase -> camel Case
    return [t for t in re.split(r"[^0-9a-z\u0600-\u06ff]+", name.lower()) if t]


def private_name_hits(path: str) -> list[str]:
    """Keywords found in any folder or file name of the path (check 1)."""
    hits: list[str] = []
    parts = Path(os.path.expandvars(path)).parts
    for part in parts:
        low = part.lower()
        toks = _tokens(part)
        spaced = " ".join(toks)
        for kw in rules().keywords:
            if kw.startswith("="):                 # "=ind": exact word only (not "index", "window")
                kw = kw[1:]
                found = kw in toks
            elif not kw.isascii() or " " in kw or "-" in kw:
                found = kw in low or kw in spaced
            elif len(kw) <= 2:
                found = kw in toks
            elif len(kw) <= 5:
                found = any(t.startswith(kw) for t in toks)
            else:
                found = kw in low
            if found and kw not in hits:
                hits.append(kw)
    return hits


def in_private_folder(path: str) -> bool:
    n = _norm(path)
    return any(is_within(n, root) for root in rules().private_folders)


# --------------------------------------------------------------------------- content (check 2)
def _iban_ok(s: str) -> bool:
    s = s.replace(" ", "").upper()
    if not 15 <= len(s) <= 34:
        return False
    moved = s[4:] + s[:4]
    digits = "".join(str(int(c, 36)) for c in moved)
    return int(digits) % 97 == 1


def _bsn_ok(s: str) -> bool:
    d = [int(c) for c in re.sub(r"\D", "", s)]
    if len(d) != 9 or len(set(d)) == 1:
        return False
    total = sum(d[i] * (9 - i) for i in range(8)) - d[8]
    return total % 11 == 0


def _luhn_ok(s: str) -> bool:
    d = [int(c) for c in re.sub(r"\D", "", s)][::-1]
    if not 13 <= len(d) <= 19 or d[-1] not in (3, 4, 5, 6):
        return False
    total = sum(x if i % 2 == 0 else (x * 2 - 9 if x * 2 > 9 else x * 2) for i, x in enumerate(d))
    return total % 10 == 0


IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
BSN_RE = re.compile(r"\b\d{9}\b|\b\d{4}\.\d{2}\.\d{3}\b|\b\d{3}[ .]\d{3}[ .]\d{3}\b")
BSN_CONTEXT = re.compile(r"bsn|burgerservice|sofi|citizen service|persoonsnummer|persoonlijk nummer", re.I)
CARD_RE = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
SECRET_RE = re.compile(
    r"(?im)^(?P<key>[^\n]{0,30}?\b(?:password|passwd|pwd|wachtwoord|pin ?code|pincode|api[_ -]?key|secret|token|كلمة السر)\b[^\n:=]{0,10}[:=]\s*)(?P<val>\S[^\n]*)$"
)


def content_hits(text: str) -> list[str]:
    hits = []
    if any(_iban_ok(m.group()) for m in IBAN_RE.finditer(text)):
        hits.append("an IBAN (bank account) number")
    for m in BSN_RE.finditer(text):
        window = text[max(0, m.start() - 60): m.end() + 20]
        if _bsn_ok(m.group()) and BSN_CONTEXT.search(window):
            hits.append("a BSN (citizen service number)")
            break
    if any(_luhn_ok(m.group()) for m in CARD_RE.finditer(text)):
        hits.append("a bank card number")
    if SECRET_RE.search(text):
        hits.append("a password or secret")
    return hits


def extract_text(path: str) -> tuple[str | None, bool]:
    """(text, scanned) read locally. scanned=True: a PDF without real text (a scan)."""
    p = Path(os.path.expandvars(path))
    ext = p.suffix.lower()
    try:
        if not p.is_file() or p.stat().st_size == 0:
            return None, False
        if ext in TEXT_EXTS:
            with open(p, "rb") as f:
                return f.read(MAX_SCAN_BYTES).decode("utf-8", errors="ignore"), False
        if ext == ".docx":
            import docx
            doc = docx.Document(str(p))
            parts = [para.text for para in doc.paragraphs]
            for table in doc.tables:
                parts += [cell.text for row in table.rows for cell in row.cells]
            return "\n".join(parts), False
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(p))
            text = "\n".join((pg.extract_text() or "") for pg in reader.pages[:15])
            return text, len(text.strip()) < 30
    except Exception:  # noqa: BLE001 - unreadable here: let the normal rules decide
        return None, False
    return None, False


def private_file_reasons(path: str) -> list[str]:
    """All reasons a file counts as private (checks 1, 2, 3 + your folders)."""
    r = rules()
    reasons = []
    if in_private_folder(path):
        reasons.append("it is in one of your private folders")
    names = private_name_hits(path)
    if names:
        reasons.append("its name contains " + ", ".join(f'"{n}"' for n in names[:4]))
    ext = Path(path).suffix.lower()
    if ext in r.always_ask_ext:
        reasons.append("it is an image (could be a scan of a personal document)")
    text, scanned = extract_text(path)
    if scanned and r.ask_scanned_pdf:
        reasons.append("it is a scanned PDF (could be a personal document)")
    if text:
        reasons += ["it contains " + h for h in content_hits(text)]
    return reasons


# --------------------------------------------------------------------------- commands
_OBFUSCATION = re.compile(
    r"-e(nc(odedcommand)?)?\s|frombase64string|invoke-expression|\biex\b|downloadstring|"
    r"downloadfile|invoke-webrequest|\biwr\b|\bcurl\b|\bwget\b|start-bitstransfer|certutil|bitsadmin|"
    r"add-mppreference|set-mppreference",
    re.I,
)
# Words that point at protected things even without a full path (e.g. "del config\safety.json").
_PROTECTED_WORDS = (r"\windows", "system32", "program files", "programdata", r"\.ssh", "user data",
                    "firefox\\profiles", ".env", "safety.json", "myagent",
                    ".claude-server-commander", "my_ai_assistant")


def command_problem(cmd: str) -> str | None:
    low = os.path.expandvars(cmd).lower().replace("/", "\\")
    if _OBFUSCATION.search(low):
        return "The command uses downloading, hidden (encoded) code or security changes, which are not allowed."
    if "downloads\\agent" in low:
        return "Commands may not touch the assistant's downloads: it never opens or runs downloaded files."
    for root in rules().never_touch:
        if root in low:
            return f"The command touches a protected location ({root})."
    for word in _PROTECTED_WORDS:
        if word in low:
            return f"The command mentions a protected item ({word.strip(chr(92))})."
    return None


# --------------------------------------------------------------------------- web
URL_ARGS = {"read_web_page": "url", "download_file": "url", "browser_navigate": "url", "browser_tabs": "url"}
TEXT_ARGS = {"web_search": ("query",), "browser_type": ("text",), "browser_fill_form": ("fields",)}
# Clicks on buttons like these may buy, send, delete or confirm something: ask first.
_RISKY_CLICK = re.compile(
    r"\b(?:buy|pay|order|checkout|check out|purchase|subscribe|sign up|register|book|reserve|donate|add to cart|cart|"
    r"delete|remove|cancel|unsubscribe|send|submit|post|publish|confirm|accept|agree|approve|transfer|"
    r"log ?in|sign ?in|log ?out|sign ?out|install|allow|"
    r"kopen|koop|betaal|bestel|afrekenen|aanmelden|inschrijven|registreren|boeken|reserveren|"
    r"verwijder|annuleer|opzeggen|verstuur|verzend|versturen|plaatsen|bevestig|akkoord|accepteer|"
    r"inloggen|uitloggen|installeer|toestaan|winkelwagen|"
    r"شراء|ادفع|دفع|اطلب|حذف|إلغاء|إرسال|ارسال|تأكيد|موافق|تسجيل)",
    re.I,
)
_COOKIE_BANNER = re.compile(r"cookie|consent|toestemming|ملفات تعريف", re.I)
# Keys that only move around the page; other keys (Enter...) may submit something.
SAFE_KEYS = {"arrowdown", "arrowup", "arrowleft", "arrowright", "pagedown", "pageup", "home", "end",
             "escape", "tab", "shift+tab", "space"}
DANGEROUS_EXT_DEFAULT = (".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jar", ".scr", ".dll",
                         ".com", ".lnk", ".reg", ".zip", ".7z", ".rar", ".iso")


def url_problem(url: str) -> str | None:
    """A reason to block this web address, or None. Only normal public http(s) sites."""
    import ipaddress
    import socket
    from urllib.parse import urlsplit

    url = str(url or "").strip()
    if url.lower() in ("about:blank",):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return f"Not a valid web address: {url[:100]!r}."
    if parts.scheme.lower() not in ("http", "https"):
        return (f"Only normal web addresses (http/https) are allowed, not {parts.scheme or 'this'}:// "
                "(no local files or browser settings pages).")
    if parts.username or parts.password:
        return "Web addresses with a user name or password in them are not allowed."
    host = (parts.hostname or "").strip(".").lower()
    if not host:
        return "The web address has no site name."
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa")):
        return "Addresses on this computer or your home network are not allowed."
    try:
        ips = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            ips = {ipaddress.ip_address(info[4][0].split("%")[0]) for info in socket.getaddrinfo(host, None)}
        except (socket.gaierror, UnicodeError, ValueError, OSError):
            return None                       # unknown site: the request itself will fail
    for ip in ips:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            return "Addresses on this computer or your home network (router, printer...) are not allowed."
    return None


def download_name(url: str, filename: str | None = None) -> str:
    """A safe file name for a download: no folders, no forbidden characters."""
    from urllib.parse import unquote, urlsplit

    name = filename or unquote(urlsplit(str(url)).path.rstrip("/").rsplit("/", 1)[-1]) or "download"
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", os.path.basename(name.replace("\\", "/"))).strip(" .")
    stem = name.split(".")[0].upper()
    if stem in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
        name = "_" + name
    return (name or "download")[:150]


def dangerous_download(name: str) -> bool:
    exts = rules().raw.get("downloads", {}).get("red_warning_extensions") or DANGEROUS_EXT_DEFAULT
    return name.lower().endswith(tuple(e.lower() for e in exts))


def _web_checks(tool: str, args: dict, v: Verdict) -> Verdict:
    from urllib.parse import unquote

    key = URL_ARGS.get(tool)
    url = args.get(key) if key else None
    if isinstance(url, str) and url:
        problem = url_problem(url)
        if problem:
            return Verdict("block", "red", [problem])
        if content_hits(unquote(url)):
            v.escalate("ask", "private", "This web address contains what looks like personal numbers "
                                         "(bank, BSN, card or password). Check it before it is sent to a website.")
    for k in TEXT_ARGS.get(tool, ()):
        text = json.dumps(args.get(k), ensure_ascii=False) if not isinstance(args.get(k), str) else args.get(k)
        if text and content_hits(text):
            v.escalate("ask", "private", "This contains what looks like personal numbers "
                                         "(bank, BSN, card or password). It would be sent to a website.")
    element = str(args.get("element", ""))
    if tool == "browser_click" and _RISKY_CLICK.search(element) and not _COOKIE_BANNER.search(element):
        v.escalate("ask", "yellow", "This click may buy, send, delete, sign in or confirm something.")
    if tool == "browser_press_key" and str(args.get("key", "")).lower() not in SAFE_KEYS:
        v.escalate("ask", "yellow", "")
    if tool == "download_file":
        name = download_name(str(url or ""), args.get("filename"))
        if dangerous_download(name):
            v.escalate("ask", "red", f"{name} is a program or archive. It could harm your computer if opened. "
                                     "The assistant will never open it; only open it yourself if you trust the website.")
    return v


# --------------------------------------------------------------------------- main entry
def _paths_of(tool: str, args: dict) -> list[str]:
    out: list[str] = []
    for key in PATH_ARGS.get(tool, ()):
        value = args.get(key)
        if isinstance(value, str) and value:
            out.append(value)
        elif isinstance(value, list):
            out += [v for v in value if isinstance(v, str)]
    return out


def assess(tool: str, args: dict) -> Verdict:
    r = rules()
    if tool in r.never_given or tool not in r.allowed_tools:
        return Verdict("block", "red", [f"The tool {tool!r} is not allowed."])

    if tool in r.red:
        v = Verdict("ask", "red", ["This can change your computer; please check it carefully."])
    elif tool in r.yellow:
        v = Verdict("ask", "yellow", [])
    else:
        v = Verdict("allow", "green", [])

    if tool == "read_file" and args.get("isUrl"):
        return Verdict("block", "red", ["Reading web addresses with the file tool is not allowed (use the web tools)."])

    for raw in _paths_of(tool, args):
        problem = path_problem(raw)
        if problem:
            return Verdict("block", "red", [problem])
        if tool in READS_CONTENT:
            reasons = private_file_reasons(raw)
            if reasons:
                v.private = True
                v.escalate("ask", "private", f"{raw}: may contain personal information ({'; '.join(reasons)}).")
        elif tool == "save_outlook_draft":
            reasons = private_file_reasons(raw)
            if reasons:
                v.escalate("ask", "private", f"The attachment {os.path.basename(raw)} looks personal "
                                             f"({'; '.join(reasons)}). Drafts are also stored in your online mailbox.")

    if tool in COMMAND_TOOLS:
        problem = command_problem(str(args.get(COMMAND_TOOLS[tool], "")))
        if problem:
            return Verdict("block", "red", [problem])

    return _web_checks(tool, args, v)


# --------------------------------------------------------------------------- results
_RESULT_PATH = re.compile(r"^(?P<lead>\s*\S*\s*)(?P<path>[A-Za-z]:\\[^\n]*?)(?P<rest>:\d+\b.*)?$")


def filter_result(tool: str, args: dict, text: str) -> str:
    """Hide protected files from listings/search results; hide private file contents."""
    if tool == "list_directory":
        base = str(args.get("path", ""))
        kept, hidden = [], 0
        for line in text.splitlines():
            m = re.match(r"^\[(FILE|DIR)\]\s+(.*)$", line)
            if m:
                full = os.path.join(os.path.expandvars(base), m.group(2))
                if path_problem(full):
                    hidden += 1
                    continue
            kept.append(line)
        if hidden:
            kept.append(f"[{hidden} protected item(s) hidden by safety rules]")
        return "\n".join(kept)

    if tool in ("start_search", "get_more_search_results"):
        kept, hidden = [], 0
        for line in text.splitlines():
            m = _RESULT_PATH.match(line)
            if m and m.group("path"):
                path = m.group("path").strip()
                if path_problem(path):
                    hidden += 1
                    continue
                if m.group("rest") and (in_private_folder(path) or private_name_hits(path)):
                    line = f"{m.group('lead')}{path}{m.group('rest').split(' ', 1)[0]} [private file: content hidden]"
            kept.append(line)
        if hidden:
            kept.append(f"[{hidden} result(s) in protected locations hidden by safety rules]")
        return "\n".join(kept)

    return text


def redact(text: str) -> str:
    """'Allow with numbers hidden': mask IBAN, BSN, card numbers and secrets."""
    text = IBAN_RE.sub(lambda m: "[IBAN hidden]" if _iban_ok(m.group()) else m.group(), text)
    text = BSN_RE.sub(lambda m: "[number hidden]" if _bsn_ok(m.group()) else m.group(), text)
    text = CARD_RE.sub(lambda m: "[card number hidden]" if _luhn_ok(m.group()) else m.group(), text)
    text = SECRET_RE.sub(lambda m: m.group("key") + "[hidden]", text)
    return text
