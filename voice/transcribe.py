"""Speech -> text with Gemini (as agreed: your recording is sent to Gemini, nothing is stored).
Uses the main model and falls back to the backup model if the main one is busy."""

from __future__ import annotations

import logging
import re

log = logging.getLogger("assistant.voice")

PROMPT = ("Transcribe this recording exactly as spoken. The speaker may use English, Dutch or Arabic, "
          "or mix them; write each language in its own script. Output ONLY the spoken words, with normal "
          "punctuation. No comments, no translation, no quotes. If there is no clear speech, output nothing.")


def transcribe(wav: bytes, settings: dict) -> str:
    from google import genai
    from google.genai import types

    from agent.brain import _api_key

    client = genai.Client(api_key=_api_key())
    models = [settings["model"]["name"], settings["model"].get("fallback")]
    last_exc = None
    for model in [m for m in models if m]:
        try:
            resp = client.models.generate_content(
                model=model,
                contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"), PROMPT],
                config=types.GenerateContentConfig(temperature=0, http_options=types.HttpOptions(timeout=30_000)),
            )
            text = (resp.text or "").strip().strip('"').strip()
            if not re.search(r"[^\W\d_]", text):     # no letters at all (e.g. "0:00"): nothing was said
                text = ""
            log.info("Transcribed %d bytes with %s: %d characters", len(wav), model, len(text))
            return text
        except Exception as exc:  # noqa: BLE001
            log.warning("Transcription with %s failed: %s", model, exc)
            last_exc = exc
    raise RuntimeError(f"Speech recognition failed ({type(last_exc).__name__})")
