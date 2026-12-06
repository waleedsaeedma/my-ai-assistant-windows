"""Voice checks. Speech recognition is tested by letting a Windows voice SAY a sentence
(into memory, not out loud) and asking Gemini to write it back. No talking needed.

Run:  .venv\\Scripts\\python.exe scripts\\test_voice.py
"""

import asyncio
import io
import sys
import threading
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np  # noqa: E402

from agent.brain import load_settings  # noqa: E402
from voice.listen import RATE, Recorder  # noqa: E402
from voice.speak import Speaker, clean_for_speech, detect_language  # noqa: E402
from voice.transcribe import transcribe  # noqa: E402

results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'[PASS]' if ok else '[FAIL]'} {name}" + (f"\n        {detail}" if detail else ""))


def to_16k(wav: bytes) -> bytes:
    """Windows voices make 16 kHz mono already; keep the same format the microphone gives."""
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getframerate() == RATE and w.getnchannels() == 1
    return wav


def main() -> int:
    settings = load_settings()
    sp = Speaker.__new__(Speaker)
    sp._voices = None

    print("--- talk-back text ---")
    text, cut = clean_for_speech("## Saved\n- **C:\\Users\\x\\Desktop\\notes.txt** ([link](https://x.nl))\n```\ncode\n```")
    check("Markdown, paths, links and code are not read out", text == "Saved notes.txt link" and not cut, repr(text))
    long_text, cut = clean_for_speech("This is a sentence. " * 60)
    check("Long answers are cut at a sentence end", cut and len(long_text) <= 600 and long_text.endswith("."))
    check("Language detection EN / NL / AR",
          [detect_language(t) for t in ("I saved the file for you.", "Ik heb het bestand voor u opgeslagen.", "حفظت الملف")]
          == ["en", "nl", "ar"])
    check("Voices: English and Arabic available", sp.available("en") and sp.available("ar"))

    print("--- speech recognition (Gemini) ---")
    for lang, sentence, must in (
        ("en", "Remind me tomorrow at nine to call the bank.", ["remind", "tomorrow", "bank"]),
        ("ar", "ذكرني غدا بالاتصال بالبنك", ["غد", "البنك"]),
    ):
        box = {}
        th = threading.Thread(target=lambda: box.update(wav=asyncio.run(sp._synthesize(sentence, lang))))
        th.start()
        th.join(30)
        try:
            heard = transcribe(to_16k(box["wav"]), settings)
        except Exception as exc:  # noqa: BLE001
            heard = f"ERROR {exc}"
        check(f"Spoken {lang.upper()} sentence is written back correctly",
              all(m in heard.lower() for m in must), f"heard={heard!r}")

    print("--- microphone ---")
    rec = Recorder()
    threading.Timer(1.0, rec.stop).start()
    try:
        out = rec.record()
        check("Microphone opens; silence gives nothing to send", out is None or len(out) > 44)
    except Exception as exc:  # noqa: BLE001
        check("Microphone opens", False, repr(exc))

    silence = np.zeros(RATE, dtype=np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(silence.tobytes())
    heard = transcribe(buf.getvalue(), settings)
    check("Pure silence is not turned into made-up words", len(heard) < 15, repr(heard))

    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
