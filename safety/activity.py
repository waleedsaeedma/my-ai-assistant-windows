"""Activity history (from the action log) and Restore (from the backups).

- entries(): what the assistant did, newest first: done / failed / blocked / rejected,
  plus the backups made before a file was changed.
- restore(): YOU put a file back to the version from before the change. The current
  version is backed up first, so a restore can be undone too.
The AI has no access to any of this (logs and backups are in the protected data folder).
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from safety import audit_log, backups, guards

# Decision lines that are followed by a separate "result" line for the same call.
_APPROVALS = {"approve", "redact", "edited_and_approved"}


def _target_for(backup: str, tool: str, args: dict) -> str:
    """Which file a backup belongs to (backups are named <time>_[n_]<file name>)."""
    name = Path(backup).name
    targets = [args.get("path", "")] if tool == "restore_backup" else backups._targets(tool, args)
    for t in targets:
        if t and name.endswith("_" + Path(os.path.expandvars(t)).name):
            return os.path.normpath(os.path.expandvars(t))
    return ""


def entries(days: int = 14, limit: int = 400) -> list[dict]:
    logs = audit_log._logs_dir()
    out: list[dict] = []
    for back in range(days):
        day = datetime.now() - timedelta(days=back)
        path = logs / f"actions-{day:%Y-%m-%d}.jsonl"
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for line in reversed(lines):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            decision, result = r.get("decision"), r.get("result")
            if decision in _APPROVALS:          # belongs to a newer result line of the same call
                for item in reversed(out[-12:]):
                    if (not item["approved"] and item["kind"] in ("done", "failed")
                            and item["tool"] == r.get("tool") and item["args"] == (r.get("args") or {})):
                        item["approved"] = decision
                        break
                continue
            if result in ("ok", "error"):
                kind = "done" if result == "ok" else "failed"
            elif decision in ("blocked", "edited_but_blocked"):
                kind = "blocked"
            elif decision in ("rejected", "refused_not_approved"):
                kind = "rejected"
            else:
                continue
            args = r.get("args") or {}
            item = {
                "time": r.get("time", ""),
                "tool": r.get("tool", ""),
                "args": args if isinstance(args, dict) else {},
                "kind": kind,
                "why": "; ".join(r.get("reasons") or []) or r.get("reason") or r.get("error") or "",
                "approved": "",
                "by_user": r.get("by") == "user",
                "backups": [],
            }
            for b in r.get("backups") or []:
                target = _target_for(b, item["tool"], item["args"])
                item["backups"].append({"backup": b, "target": target, "available": bool(target) and os.path.isfile(b)})
            out.append(item)
            if len(out) >= limit:
                return out
    return out


def restore(backup: str, target: str) -> tuple[bool, str]:
    """Put `target` back to the version saved in `backup` (a user action)."""
    root = backups.backup_root().resolve()
    b = Path(backup).resolve()
    if root not in b.parents or not b.is_file():
        return False, "That backup doesn't exist (backups are kept 30 days)."
    t = os.path.normpath(str(target or ""))
    problem = guards.path_problem(t) if t else "No file to restore to."
    if problem:
        return False, f"Can't restore there: {problem}"
    made = backups.before_change("write_file", {"path": t}) if os.path.isfile(t) else []
    Path(t).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(b, t)
    audit_log.log_action("restore_backup", {"path": t, "from": str(b)}, result="ok", by="user",
                         backups=made or None)
    note = " (the version you had just now was saved too, so you can undo this)" if made else ""
    return True, f"Restored {t}{note}."
