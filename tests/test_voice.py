"""The voice at home, without the model: what it says and how, and that a bad download is never opened."""
import hashlib
import io
import os
import tarfile
import types
import unittest
import wave
from unittest import mock

from rookie import config, home_voice, voice
from rookie.__main__ import cmd_voice

from .helpers import RepoTest

NO_KEYS = {"ELEVENLABS_API_KEY": "", "GEMINI_API_KEY": "", "OPENAI_API_KEY": "", "ROOKIE_TTS": ""}


def archive(**files) -> bytes:
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:bz2") as out:
        for name, text in files.items():
            entry = tarfile.TarInfo(name.replace("__", "/").replace("_", "."))
            entry.size = len(text)
            out.addfile(entry, io.BytesIO(text))
    return packed.getvalue()


class Aloud(unittest.TestCase):
    def test_it_reads_like_a_person(self):
        for written, said in {"Your bill is ₪144, up from ₪119.": "Your bill is 144 shekels, up from 119 shekels.",
                              "It costs 1 ₪, or 49.90 NIS.": "It costs 1 shekel, or 49.90 shekels.",
                              "That is ₪1,249.50 in all, NIS.": "That is 1,249.50 shekels in all, NIS.",
                              "You used 55 GB of 50GB.": "You used 55 gigabytes of 50 gigabytes.",
                              "It arrived on 2026-12-09.": "It arrived on December 9.",
                              "Call 050-000-0004.": "Call 050-000-0004.",
                              "Is this Tamar? Hoopoe here.": "Is this tamaar? hoopoo here."}.items():
            self.assertEqual(home_voice.aloud(written), said)


class ItsPython(unittest.TestCase):
    def test_a_python_that_is_too_new_is_told_so(self):
        """There is no package of the engine for it. pip then tries to build one for minutes, and fails."""
        with mock.patch.object(home_voice, "NEWEST_PYTHON", (3, 1)), \
                mock.patch.object(home_voice, "installed", lambda: False), \
                self.assertRaises(config.Trouble) as told:
            cmd_voice(types.SimpleNamespace(compare=False, say=""))
        self.assertIn("needs 3.1 or older", str(told.exception))

    def test_the_list_of_packages_leaves_it_out_there(self):
        major, minor = home_voice.NEWEST_PYTHON
        self.assertIn(f'{home_voice.ENGINE}; python_version < "{major}.{minor + 1}"',
                      (config.ROOT / "requirements-voice.txt").read_text(encoding="utf-8"))


class AtHome(RepoTest):
    def setUp(self):
        super().setUp()
        self.home = self.folder() / "voice"
        for patch in (mock.patch.object(home_voice, "FOLDER", self.home), mock.patch.dict(os.environ, NO_KEYS),
                      mock.patch.object(home_voice, "installed", lambda: True)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(home_voice.speak.cache_clear)

    def get(self, packed: bytes, checksum: str) -> None:
        source = mock.MagicMock()
        source.__enter__.return_value = io.BytesIO(packed)
        with mock.patch.object(home_voice.urllib.request, "urlopen", return_value=source), \
                mock.patch.object(home_voice, "SHA256", checksum):
            home_voice.download(lambda done, size: None)

    def test_the_download_keeps_what_it_needs(self):
        packed = archive(kokoro__model_onnx=b"brain", kokoro__voices_bin=b"54 people", kokoro__lexicon_zh=b"not needed")
        self.assertFalse(home_voice.ready())
        self.get(packed, hashlib.sha256(packed).hexdigest())
        self.assertTrue(home_voice.ready())
        self.assertEqual(sorted(path.name for path in self.home.iterdir()), ["model.onnx", "voices.bin"])
        self.assertEqual([path.name for path in self.home.parent.iterdir()], ["voice"])     # nothing left lying around

    def test_another_file_is_never_opened(self):
        packed = archive(kokoro__model_onnx=b"something else")
        with self.assertRaises(OSError), mock.patch.object(home_voice.tarfile, "open") as opened:
            self.get(packed, home_voice.SHA256)
        opened.assert_not_called()
        self.assertFalse(home_voice.ready())

    def test_it_speaks_english_one_sentence_at_a_time(self):
        self.home.mkdir()
        (self.home / "model.onnx").touch()
        engine = mock.Mock()
        engine.generate.return_value = types.SimpleNamespace(samples=[0.0, 0.25, -0.6])
        with mock.patch.object(home_voice, "engine", lambda: engine):
            self.assertEqual(voice.voices("Your bill is ₪144."), ["kokoro"])
            self.assertEqual(voice.breaths("Sure. Can I have your ID?"), ["Sure.", "Can I have your ID?"])
            sound, kind = voice.speak("It is ₪25.")
        self.assertEqual((kind, engine.generate.call_args[0]), ("audio/wav", ("It is 25 shekels.",)))
        with wave.open(io.BytesIO(sound)) as file:
            self.assertEqual((file.getframerate(), file.getnframes()), (24000, 3))
            loudest = (-29490).to_bytes(2, "little", signed=True)
            self.assertEqual(file.readframes(3)[4:], loudest)

    def test_hebrew_is_left_to_someone_else(self):
        self.home.mkdir()
        (self.home / "model.onnx").touch()
        self.assertEqual(voice.voices("שלום"), [])
        with self.assertRaises(voice.VoiceError):
            voice.speak("שלום")
        with mock.patch.dict(os.environ, ELEVENLABS_API_KEY="key"):
            self.assertEqual(voice.voices("שלום"), ["elevenlabs"])
            self.assertEqual(voice.voices("Hello"), ["elevenlabs", "kokoro"])
            with mock.patch.dict(os.environ, ROOKIE_TTS="kokoro"):
                self.assertEqual(voice.voices("Hello"), ["kokoro", "elevenlabs"])


if __name__ == "__main__":
    unittest.main()
