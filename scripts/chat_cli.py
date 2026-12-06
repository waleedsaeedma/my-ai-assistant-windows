"""Simple terminal chat to test the brain (Phase 2).

This is only for testing. The real assistant will use the Alt+A pop-up bar.

Run:   .venv\\Scripts\\python.exe scripts\\chat_cli.py
Type:  /new   start a new chat (forget this conversation)
       /quit  exit (or Ctrl+C)
"""

import logging
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from langchain_core.messages import AIMessageChunk, HumanMessage  # noqa: E402

from agent.graph import build_assistant  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="  (%(message)s)")
for noisy in ("httpx", "google_genai", "langchain_google_genai"):
    logging.getLogger(noisy).setLevel(logging.ERROR)


def chunk_text(chunk) -> str:
    return str(getattr(chunk, "text", "") or "")


def main() -> None:
    a = build_assistant()
    thread = str(uuid.uuid4())
    print(f"My AI Assistant (test chat). Main: {a.main_model} | backup: {a.backup_model}")
    print("Type /new for a new chat, /quit to exit.\n")

    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text.lower() in ("/quit", "/exit"):
            break
        if text.lower() == "/new":
            thread = str(uuid.uuid4())
            print("(new chat started)\n")
            continue

        print("Assistant: ", end="", flush=True)
        try:
            for chunk, meta in a.agent.stream(
                {"messages": [HumanMessage(text)]},
                config={"configurable": {"thread_id": thread}},
                stream_mode="messages",
            ):
                if isinstance(chunk, AIMessageChunk) and meta.get("langgraph_node") == "model":
                    print(chunk_text(chunk), end="", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"\n[Error: {type(exc).__name__}: {str(exc)[:300]}]")
        print(f"\n  [answered by {a.switch.last_used}]\n")


if __name__ == "__main__":
    main()
