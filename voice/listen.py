"""Record your voice from the microphone until you stop talking.

- Starts when you click the mic (or press Ctrl+Space in the bar).
- Stops by itself after ~1.3 s of silence once you've spoken, after 30 s, or when you click again.
- Gives up after 7 s if it hears nothing.
- Nothing is recorded or kept when the mic is off; the recording is only held in memory.
"""

from __future__ import annotations

import io
import threading
import time
import wave
from typing import Callable

import numpy as np

RATE = 16000
BLOCK = 480                    # 30 ms
SILENCE_END_S = 1.3
MAX_S = 30
NO_SPEECH_GIVE_UP_S = 7


class Recorder:
    def __init__(self):
        self._stop = threading.Event()

    def stop(self) -> None:
        """Finish now (keeps what was said so far)."""
        self._stop.set()

    def record(self, on_level: Callable[[float], None] | None = None) -> bytes | None:
        """Blocking. Returns WAV bytes, or None if no speech was heard."""
        import sounddevice as sd

        self._stop.clear()
        frames: list[np.ndarray] = []
        noise: list[float] = []
        spoke_at = None
        last_voice = None
        start = time.monotonic()
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as stream:
            while not self._stop.is_set():
                block, _ = stream.read(BLOCK)
                block = block[:, 0].copy()
                frames.append(block)
                rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))
                now = time.monotonic() - start
                if now < 0.3:                          # first 0.3 s: learn the room's background noise
                    noise.append(rms)
                    continue
                floor = (sum(noise) / len(noise)) if noise else 100.0
                threshold = max(350.0, floor * 3.0)
                if on_level:
                    on_level(min(1.0, rms / (threshold * 4)))
                if rms > threshold:
                    last_voice = now
                    spoke_at = spoke_at if spoke_at is not None else now
                if spoke_at is None and now > NO_SPEECH_GIVE_UP_S:
                    return None
                if spoke_at is not None and now - last_voice > SILENCE_END_S:
                    break
                if now > MAX_S:
                    break
        if spoke_at is None:
            return None
        audio = np.concatenate(frames)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(audio.tobytes())
        return buf.getvalue()
