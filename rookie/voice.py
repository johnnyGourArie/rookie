"""Speech to text and text to speech, as two separate services around the same loop.

Not an all-in-one voice agent: what Rookie hears and says goes through the same
code as typed words, so every step stays visible. The screen page records the
microphone and plays the sound; this file only calls the services.

    ears:  ElevenLabs Scribe or OpenAI      (ROOKIE_STT)
    voice: ElevenLabs or Google Gemini TTS  (ROOKIE_TTS)
"""
from __future__ import annotations

import io
import os
import re
import wave

HEBREW = re.compile("[\u0590-\u05ff]")
EXTENSIONS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg",
              "audio/wav": "wav", "audio/mpeg": "mp3"}


class VoiceError(Exception):
    pass


def _setting(name: str, default: str) -> str:
    return os.environ.get(name) or default


def ears() -> list[str]:
    """The speech-to-text services that have a key, preferred one first."""
    found = [name for name, key in (("elevenlabs", "ELEVENLABS_API_KEY"), ("openai", "OPENAI_API_KEY"))
             if os.environ.get(key)]
    return sorted(found, key=lambda name: name != os.environ.get("ROOKIE_STT"))


def voices() -> list[str]:
    """The text-to-speech services that have a key, preferred one first."""
    found = [name for name, key in (("elevenlabs", "ELEVENLABS_API_KEY"), ("gemini", "GEMINI_API_KEY"))
             if os.environ.get(key)]
    return sorted(found, key=lambda name: name != os.environ.get("ROOKIE_TTS"))


def _call(service: str, request):
    try:
        return request()
    except ImportError:
        raise VoiceError("Install the voice extras:  pip install -r requirements-voice.txt")
    except Exception as error:          # each SDK has its own error types
        raise VoiceError(f"{service}: {error}")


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
        raise VoiceError("No speech-to-text key. Set ELEVENLABS_API_KEY or OPENAI_API_KEY in .env.")
    return _call(service, {"elevenlabs": elevenlabs, "openai": openai}[service]).strip()


def speak(text: str, service: str | None = None) -> tuple[bytes, str]:
    """Returns (audio, mime type)."""
    service = service or next(iter(voices()), None)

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
        sound = io.BytesIO()
        with wave.open(sound, "wb") as out:          # the service returns raw 24 kHz samples
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(24000)
            out.writeframes(response.candidates[0].content.parts[0].inline_data.data)
        return sound.getvalue(), "audio/wav"

    if service not in ("elevenlabs", "gemini"):
        raise VoiceError("No text-to-speech key. Set ELEVENLABS_API_KEY or GEMINI_API_KEY in .env.")
    return _call(service, {"elevenlabs": elevenlabs, "gemini": gemini}[service])


SAMPLE = "שלום, כאן רוקי. החשבון שלך עלה בגלל קנס איחור של 25 שקלים. לבטל אותו?"


def compare(folder) -> None:
    """Say the same Hebrew sentence with every voice, and let every set of ears read it back."""
    folder.mkdir(parents=True, exist_ok=True)
    if not voices():
        raise VoiceError("No text-to-speech key. Set ELEVENLABS_API_KEY or GEMINI_API_KEY in .env.")
    print(f"Said:  {SAMPLE}")
    for voice in voices():
        try:
            audio, mime = speak(SAMPLE, voice)
        except VoiceError as error:
            print(f"\n{error}")
            continue
        path = folder / f"{voice}.{EXTENSIONS[mime]}"
        path.write_bytes(audio)
        print(f"\n{voice}: listen to {path}")
        for service in ears():
            try:
                print(f"  {service} heard: {transcribe(audio, mime, 'he', service)}")
            except VoiceError as error:
                print(f"  {error}")
