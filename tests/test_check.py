"""The set-up check: one line for each part, and what to do about it."""
import contextlib
import io
import re
import sys
from unittest import mock

from rookie import check, config, console, home_voice, models, voice
from rookie.config import COMMAND

from .helpers import GitHubTest


class SetUp(GitHubTest):
    def lines(self) -> dict:
        """{part: (mark, what it says)}"""
        said = io.StringIO()
        with contextlib.redirect_stdout(said), mock.patch.object(config, "ROOT", self.root), \
                mock.patch.multiple(console, COLORS=False, WATCHED=False):
            self.ready = check.run(self.settings)
        self.said = re.sub(r"\n {4,}", " ", said.getvalue())
        return {part: (mark, text) for mark, part, text in re.findall(r"^  ([✓✗–]) (\w+) +(.*)$", self.said, re.M)}

    def test_everything_in_place(self):
        with mock.patch.multiple(voice, speak=lambda word: (b"sound", "audio/wav"), voices=lambda text="": ["gemini"],
                                 ears=lambda: ["openai"], transcribe=lambda *a: "שלום."):
            found = self.lines()
        self.assertTrue(self.ready)
        self.assertEqual([(part, mark) for part, (mark, _) in found.items()],
                         [("Watch", "✓"), ("Think", "✓"), ("Talk", "✓"), ("Repair", "✓")])
        self.assertEqual(found["Talk"][1], "Gemini said “שלום”, and OpenAI heard “שלום.”.")
        self.assertIn(f"Next:  {COMMAND} train", self.said)

    def test_what_is_missing_says_what_to_do(self):
        self.settings.provider = "anthropic"
        with mock.patch.dict("os.environ", ELEVENLABS_API_KEY="", GEMINI_API_KEY="", OPENAI_API_KEY=""), \
                mock.patch.dict(sys.modules, anthropic=None), mock.patch.object(home_voice, "ready", lambda: False), \
                mock.patch.object(models.sys, "version_info", (3, 12)), \
                mock.patch.object(check.pulls.shutil, "which", return_value=None):
            found = self.lines()
        self.assertFalse(self.ready)
        self.assertEqual([mark for mark, _ in found.values()], ["✓", "✗", "–", "✓"])
        self.assertIn("pip install -r requirements.txt", found["Think"][1])
        self.assertIn(f"{COMMAND} voice", found["Talk"][1])
        self.assertIn("https://cli.github.com", found["Repair"][1])
        self.assertIn("ollama pull", self.said)

    def test_an_old_python_is_told_so(self):
        self.settings.provider = "anthropic"
        with mock.patch.object(models.sys, "version_info", (3, 9)):
            self.assertRegex(self.lines()["Think"][1], "Python 3.9 is too old.*python.org")

    def test_every_example_setting_can_be_switched_on(self):
        example = (config.ROOT / ".env.example").read_text(encoding="utf-8")
        path = self.folder() / ".env"
        path.write_text(re.sub("^# (?=[A-Z_]+=)", "", example, flags=re.M), encoding="utf-8")
        with mock.patch.dict("os.environ", {}, clear=True):
            config.load_dotenv(path)
            found = config.load()
        self.assertEqual((found.provider, found.max_run_cost, found.max_cost, found.workers),
                         ("openai", 10, 0.5, 2))
