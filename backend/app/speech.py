"""Text → a spoken voice note (OpenAI speech), the other way round from transcribe.py. Used by the Monday profit note.
With no OpenAI key in local development a second of silence comes back, so the page can be built and tested."""
import io
import wave

import httpx

from .config import settings

URL = "https://api.openai.com/v1/audio/speech"
MODEL = "gpt-4o-mini-tts"
VOICE = "coral"
STYLE = {
    "en": "A warm, calm Indian business adviser speaking to a shop or factory owner. Indian English accent, clear and unhurried.",
    "hi": "A warm, calm Indian business adviser speaking everyday Hindi to a shop or factory owner. Clear and unhurried.",
}


class SpeechError(Exception):
    """The voice could not be made; the caller shows the note in writing instead."""


def available() -> bool:
    return bool(settings.openai_api_key or settings.local_dev)


def _silence() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 8000)
    return out.getvalue()


async def speak(text: str, lang: str = "en") -> tuple[bytes, str]:
    """(audio, content type)"""
    if not settings.openai_api_key:
        if settings.local_dev:
            return _silence(), "audio/wav"
        raise SpeechError("no speech key")
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(URL, headers={"authorization": f"Bearer {settings.openai_api_key}"},
                                  json={"model": MODEL, "voice": VOICE, "input": text, "instructions": STYLE.get(lang, STYLE["en"]),
                                        "response_format": "mp3"})
    except httpx.HTTPError as e:
        raise SpeechError("The speech engine could not be reached") from e
    if r.status_code != 200 or not r.content:
        from .ai.provider import needs_fix
        from .services import note_ai_failure
        err = SpeechError(f"openai {r.status_code}: {r.text[:200]}")
        if needs_fix(err):          # a refused key or an empty account: the admins are told
            await note_ai_failure("profit voice note", err)
        raise err
    return r.content, "audio/mpeg"
