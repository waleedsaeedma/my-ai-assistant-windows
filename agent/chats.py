"""Saved chats: a small list (title, dates) next to LangGraph's saved conversations.

Both live in %LOCALAPPDATA%\\MyAgent\\chats.db, only on this laptop (the AI can't touch
that folder, and *.db is never uploaded to GitHub). Old chats are deleted after
keep_chats_days (settings); you can also delete them yourself in the settings window.
"""

from __future__ import annotations

import re
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from tasks.store import nice_time

SPOKEN = "[spoken] "


def title_from(text: str) -> str:
    text = text[len(SPOKEN):] if text.startswith(SPOKEN) else text
    text = re.sub(r"\s+", " ", text).strip()
    return (text[:70] + "…") if len(text) > 70 else (text or "(empty)")


def chat_turns(messages: list) -> list[dict]:
    """Saved messages -> what the bar shows: [{you, spoken, md}] (md = the answer as Markdown).
    Tool steps are skipped; all the AI's text in one turn is joined."""
    from langchain_core.messages import AIMessage, HumanMessage
    turns: list[dict] = []
    for m in messages:
        text = str(getattr(m, "text", "") or "").strip()
        if isinstance(m, HumanMessage):
            if text.startswith("Here is a summary of the conversation"):
                continue                           # (made by the app when a chat gets long)
            for marker, icon in (("\n\n[Text I selected", "📋"), ("\n\n[A picture of my screen is attached", "📷")):
                if marker in text:                 # show the question, not the whole attachment
                    text = text.split(marker, 1)[0] + f"  {icon}"
            spoken = text.startswith(SPOKEN)
            turns.append({"you": text[len(SPOKEN):] if spoken else text, "spoken": spoken, "md": ""})
        elif isinstance(m, AIMessage) and text and turns:
            turns[-1]["md"] += ("\n\n" if turns[-1]["md"] else "") + text
    return turns


class ChatIndex:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, timeout=10)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute("CREATE TABLE IF NOT EXISTS chats (thread_id TEXT PRIMARY KEY, title TEXT NOT NULL,"
                             " created TEXT NOT NULL, updated TEXT NOT NULL)")

    def touch(self, thread_id: str, first_text: str) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._db:
            self._db.execute("INSERT OR IGNORE INTO chats VALUES (?, ?, ?, ?)",
                             (thread_id, title_from(first_text), now, now))
            self._db.execute("UPDATE chats SET updated = ? WHERE thread_id = ?", (now, thread_id))

    def list(self, limit: int = 300) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT thread_id, title, updated FROM chats ORDER BY updated DESC LIMIT ?",
                                    (limit,)).fetchall()
        return [{"id": r[0], "title": r[1], "when": nice_time(datetime.fromisoformat(r[2]))} for r in rows]

    def exists(self, thread_id: str) -> bool:
        with self._lock:
            return self._db.execute("SELECT 1 FROM chats WHERE thread_id = ?", (thread_id,)).fetchone() is not None

    def delete(self, thread_id: str) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM chats WHERE thread_id = ?", (thread_id,))

    def all_ids(self) -> list[str]:
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT thread_id FROM chats")]

    def older_than(self, days: int) -> list[str]:
        if days <= 0:                            # 0 = keep forever
            return []
        cut = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT thread_id FROM chats WHERE updated < ?", (cut,))]

    def close(self) -> None:
        with self._lock:
            self._db.close()
