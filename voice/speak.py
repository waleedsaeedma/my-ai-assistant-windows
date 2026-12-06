"""Talk back with the built-in Windows voices (offline, free; nothing is sent anywhere).

- Speaks the answer when you asked by voice (settings: talk_back, talk_back_only_when_spoken).
- Picks a voice for the answer's language: English (Zira/Mark/David) and Arabic (Hoda) are on
  this laptop. For Dutch, add the free Dutch voice: Windows Settings > Time & Language > Speech >
  Add voices > Nederlands. Without it, Dutch answers are only shown, not spoken.
- Reads at most ~600 characters (the rest stays on screen); code and links are skipped.
- Stops when you press Esc, click the mic, or ask something new.
"""

from __future__ import annotations

import asyncio
import io
import logging
import queue
import re
import threading
import wave
from typing import Callable

import numpy as np

log = logging.getLogger("assistant.voice")
MAX_CHARS = 600
PREFERRED = {"en": ("Zira", "Mark", "David"), "ar": ("Hoda",), "nl": ("Frank", "Colette")}

_NL = set("de het een en is niet je jij u van voor met dat op ik wij zijn ook maar wel hier daar naar om "
          "bij uit wordt kunt heeft hebt dit deze".split())
_EN = set("the a an and is not you your of for with that on i we are also but here there to at by from "
          "it this these can has have".split())


def detect_language(text: str) -> str:
    arabic = len(re.findall(r"[\u0600-\u06ff]", text))
    letters = len(re.findall(r"[A-Za-z\u0600-\u06ff]", text)) or 1
    if arabic / letters > 0.3:
        return "ar"
    words = re.findall(r"[a-zA-Zëéèïöü]+", text.lower())
    nl = sum(w in _NL for w in words)
    en = sum(w in _EN for w in words)
    return "nl" if nl > en else "en"


def clean_for_speech(md: str) -> tuple[str, bool]:
    """Markdown answer -> plain sentences. Returns (text, was_cut)."""
    t = re.sub(r"```.*?```", " ", md, flags=re.S)                     # code blocks: shown, not read
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)                   # [text](link) -> text
    t = re.sub(r"https?://\S+", "", t)                                  # bare links
    t = re.sub(r"(?m)^\s*\|.*\|\s*$", "", t)                           # tables
    t = re.sub(r"[A-Za-z]:\\(?:[^\\\n]+\\)*([^\\\n]+)", r"\1", t)      # C:\...\file.txt -> file.txt
    t = re.sub(r"(?m)^\s{0,3}(#+|[-*+]|\d+\.)\s+", "", t)              # headings, list markers
    t = re.sub(r"[*_~>#()\[\]]+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= MAX_CHARS:
        return t, False
    cut = t[:MAX_CHARS]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), cut.rfind("؟ "))
    return (cut[: end + 1] if end > 200 else cut), True


class Speaker:
    def __init__(self, on_state: Callable[[bool], None] | None = None):
        self.on_state = on_state
        self._q: queue.Queue[tuple[str, str]] = queue.Queue()
        self._voices = None
        threading.Thread(target=self._worker, daemon=True, name="speaker").start()

    # ---- public ----
    def available(self, lang: str) -> bool:
        return self._voice_for(lang) is not None

    def speak(self, markdown: str) -> str | None:
        """Queue an answer to be spoken. Returns a short note if it can't be spoken."""
        text, cut = clean_for_speech(markdown)
        if not text:
            return None
        lang = detect_language(text)
        if not self.available(lang):
            return {"nl": "No Dutch voice installed (Windows Settings > Time & Language > Speech > Add voices)."}.get(
                lang, f"No voice installed for this language ({lang}).")
        if cut:
            text += {"nl": " De rest staat op het scherm.", "ar": " والباقي على الشاشة."}.get(lang, " The rest is on screen.")
        self.stop()
        self._q.put((text, lang))
        return None

    def stop(self) -> None:
        while not self._q.empty():
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:  # noqa: BLE001
            pass

    # ---- inside ----
    def _all_voices(self):
        if self._voices is None:
            from winrt.windows.media.speechsynthesis import SpeechSynthesizer
            self._voices = list(SpeechSynthesizer.all_voices)
        return self._voices

    def _voice_for(self, lang: str):
        try:
            voices = [v for v in self._all_voices() if v.language.lower().startswith(lang)]
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not list Windows voices: %s", exc)
            return None
        for name in PREFERRED.get(lang, ()):
            for v in voices:
                if name.lower() in v.display_name.lower():
                    return v
        return voices[0] if voices else None

    async def _synthesize(self, text: str, lang: str) -> bytes:
        from winrt.windows.media.speechsynthesis import SpeechSynthesizer
        from winrt.windows.storage.streams import DataReader

        synth = SpeechSynthesizer()
        synth.voice = self._voice_for(lang)
        stream = await synth.synthesize_text_to_stream_async(text)
        reader = DataReader(stream.get_input_stream_at(0))
        await reader.load_async(stream.size)
        buf = bytearray(stream.size)
        reader.read_bytes(buf)
        return bytes(buf)

    def _worker(self) -> None:
        import sounddevice as sd

        while True:
            text, lang = self._q.get()
            try:
                wav = asyncio.run(self._synthesize(text, lang))
                with wave.open(io.BytesIO(wav)) as w:
                    rate = w.getframerate()
                    audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
                if self.on_state:
                    self.on_state(True)
                sd.play(audio, rate)
                sd.wait()                               # returns early when stop() is called
            except Exception as exc:  # noqa: BLE001
                log.warning("Talk-back failed: %s", exc)
            finally:
                if self.on_state:
                    self.on_state(False)
