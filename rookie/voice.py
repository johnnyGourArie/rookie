"""Speech to text and text to speech, as two separate services around the same loop.

Not an all-in-one voice agent: what Rookie hears and says goes through the same
code as typed words, so every step stays visible. The screen page records the
microphone and plays the sound; this file only calls the services.

    ears:  ElevenLabs Scribe or OpenAI                              (ROOKIE_STT)
    voice: ElevenLabs, Google Gemini TTS, or one on this computer  (ROOKIE_TTS)

With none of them the browser listens and speaks itself.
"""
from __future__ import annotations

import io
import os
import re
import wave

from . import home_voice
from .config import HEBREW, PYTHON, Trouble

EXTENSIONS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg",
              "audio/wav": "wav", "audio/mpeg": "mp3"}
NAMES = {"elevenlabs": "ElevenLabs", "openai": "OpenAI", "gemini": "Gemini", "kokoro": "Kokoro"}
SAMPLE = "שלום, כאן רוקי. החשבון שלך עלה בגלל קנס איחור של 25 שקלים. לבטל אותו?"


class VoiceError(Trouble):
    pass


def _setting(name: str, default: str) -> str:
    return os.environ.get(name) or default


def ears() -> list[str]:
    """The speech-to-text services that have a key, preferred one first."""
    found = [name for name, key in (("elevenlabs", "ELEVENLABS_API_KEY"), ("openai", "OPENAI_API_KEY"))
             if os.environ.get(key)]
    return sorted(found, key=lambda name: name != os.environ.get("ROOKIE_STT"))


def voices(text: str = "") -> list[str]:
    """What can say this out loud, preferred one first: the services that have a key, then the voice at home."""
    found = [name for name, key in (("elevenlabs", "ELEVENLABS_API_KEY"), ("gemini", "GEMINI_API_KEY"))
             if os.environ.get(key)]
    if home_voice.ready() and not HEBREW.search(text):
        found.append("kokoro")
    return sorted(found, key=lambda name: name != os.environ.get("ROOKIE_TTS"))


def breaths(text: str) -> list[str]:
    """What is said in one go. The voice at home makes its sound here, and takes about a quarter of the time
    that it then speaks. So it gets one sentence at a time, and the first one starts sooner."""
    return re.split(r"(?<=[.!?;])\s+", text) if voices(text)[:1] == ["kokoro"] else [text]


def warm_up(first_words: str) -> None:
    """The voice at home needs a few seconds to start. So it practices its first words before anyone calls."""
    for part in breaths(first_words) if voices(first_words)[:1] == ["kokoro"] else ():
        speak(part)


def wav(samples: bytes, rate: int) -> bytes:
    """A sound file around raw 16-bit samples."""
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples)
    return file.getvalue()


def _call(service: str, request):
    try:
        return request()
    except ImportError:
        raise VoiceError(f"The package for {NAMES[service]} is missing. Get it with:  "
                         f"{PYTHON} -m pip install -r requirements-voice.txt") from None
    except Exception as error:          # each SDK has its own error types
        raise VoiceError(f"{NAMES[service]} said: {error}") from error


def transcribe(audio: bytes, mime: str, language: str | None = None, service: str | None = None) -> str:
    service = service or next(iter(ears()), None)
    mime = mime.split(";")[0]
    file = (f"speech.{EXTENSIONS.get(mime, 'webm')}", audio, mime)

    def elevenlabs():
        from elevenlabs.client import ElevenLabs
        hint = {"language_code": language} if language else {}
        return ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"]).speech_to_text.convert(
            model_id=_setting("ROOKIE_ELEVENLABS_STT_MODEL", "scribe_v3"), file=file, **hint).text

    def openai():
        import openai
        hint = {"languages": [language]} if language else {}
        return openai.OpenAI().audio.transcriptions.create(
            model=_setting("ROOKIE_OPENAI_STT_MODEL", "gpt-transcribe"), file=file, **hint).text

    if service not in ("elevenlabs", "openai"):
        raise VoiceError("Nothing here can listen. Put ELEVENLABS_API_KEY or OPENAI_API_KEY in a file called .env.")
    return _call(service, {"elevenlabs": elevenlabs, "openai": openai}[service]).strip()


def speak(text: str, service: str | None = None) -> tuple[bytes, str]:
    """Returns (audio, mime type)."""
    service = service or next(iter(voices(text)), None)

    def elevenlabs():
        from elevenlabs.client import ElevenLabs
        chunks = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"]).text_to_speech.convert(
            _setting("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb"), text=text,
            model_id=_setting("ROOKIE_ELEVENLABS_TTS_MODEL", "eleven_v3"),
            language_code="he" if HEBREW.search(text) else "en", output_format="mp3_44100_128")
        return b"".join(chunks), "audio/mpeg"

    def gemini():
        from google import genai
        from google.genai import types
        voice = types.PrebuiltVoiceConfig(voice_name=_setting("ROOKIE_GEMINI_VOICE", "Kore"))
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])     # keep it: dropping it closes it
        response = client.models.generate_content(
            model=_setting("ROOKIE_GEMINI_TTS_MODEL", "gemini-3.8-flash-tts"), contents=text,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(prebuilt_voice_config=voice))))
        sound = response.candidates[0].content.parts[0].inline_data
        if sound.data.startswith(b"RIFF"):              # the newer voices send a finished file
            return sound.data, "audio/wav"
        rate = re.search(r"rate=(\d+)", sound.mime_type or "")          # the older ones only the samples
        return wav(sound.data, int(rate[1]) if rate else 24000), "audio/wav"

    def kokoro():
        return wav(home_voice.speak(text), home_voice.RATE), "audio/wav"

    if service not in ("elevenlabs", "gemini", "kokoro"):
        raise VoiceError("Nothing here can say that. Put ELEVENLABS_API_KEY or GEMINI_API_KEY in a file called .env.")
    return _call(service, {"elevenlabs": elevenlabs, "gemini": gemini, "kokoro": kokoro}[service])

