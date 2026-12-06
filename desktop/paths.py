"""Clickable file paths in answers.

linkify_paths(html): finds Windows paths (C:\\...) in the answer's HTML and turns the ones
that really exist on disk into links. Only the longest part that exists becomes the link,
so "C:\\Users\\me\\notes.txt is ready." links just the path.

show_in_explorer(path): opens File Explorer AT the item (the file is selected).
It never opens or runs the file itself, and network paths are refused.
"""

from __future__ import annotations

import html
import logging
import os
import re
import subprocess

log = logging.getLogger("assistant.paths")

_TAG = re.compile(r"(<[^>]+>)")
# A drive path; it stops where the next drive path starts ("C:\a and D:\b" = two paths).
_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?:(?![A-Za-z]:[\\/])[^<>\"|?*\r\n])*")
_TRAIL = ".,;:!?)]}'\" \t"
_MAX_LEN = 400
_MAX_TRIES = 60


def _existing_prefix(text: str) -> str | None:
    """The longest start of `text` that is an existing file or folder."""
    text = text[:_MAX_LEN]
    ends = [i for i in range(len(text), 2, -1)
            if i == len(text) or text[i] in " \t,;)]}'\"\\/"]
    for i in ends[:_MAX_TRIES]:
        cand = text[:i].rstrip(_TRAIL)
        if len(cand) >= 3 and os.path.exists(cand):
            return cand
    return None


def _link(path: str) -> str:
    return (f'<a class="path" data-path="{html.escape(path, quote=True)}" '
            f'title="Show in File Explorer">{html.escape(path, quote=False)}</a>')


def _linkify_text(segment: str) -> str:
    raw = html.unescape(segment)
    out, pos = [], 0
    for m in _PATH.finditer(raw):
        found = _existing_prefix(m.group(0))
        if not found:
            continue
        out.append(html.escape(raw[pos:m.start()], quote=False))
        out.append(_link(found))
        pos = m.start() + len(found)
    if not out:
        return segment                                   # nothing changed: keep as it was
    out.append(html.escape(raw[pos:], quote=False))
    return "".join(out)


def linkify_paths(rendered_html: str) -> str:
    """Add links to existing paths in text, never inside tags or existing links."""
    parts = _TAG.split(rendered_html)
    in_link = 0
    for i, part in enumerate(parts):
        if i % 2:                                        # a tag
            low = part.lower()
            if re.match(r"<a[\s>]", low):
                in_link += 1
            elif low.startswith("</a"):
                in_link = max(0, in_link - 1)
        elif part and not in_link and ":" in part:
            parts[i] = _linkify_text(part)
    return "".join(parts)


def show_in_explorer(path: str) -> bool:
    """Open File Explorer at `path`. Returns False if the path isn't a local existing item."""
    path = str(path or "").strip()
    if not re.match(r"^[A-Za-z]:[\\/]", path) or '"' in path:
        return False                                     # no network (\\server) or odd paths
    path = os.path.normpath(path)
    if os.path.isdir(path):
        cmd = f'explorer "{path}"'
    elif os.path.exists(path):
        cmd = f'explorer /select,"{path}"'               # shows the file selected, doesn't open it
    else:
        return False
    subprocess.Popen(cmd)                                # noqa: S603 (fixed program, checked path)
    log.info("Showed in Explorer: %s", path)
    return True
