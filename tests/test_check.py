"""The set-up check: one line for each part, and what to do about it."""
import contextlib
import io
import re
from unittest import mock

from rookie import check, config, voice

from .helpers import GitHubTest


class SetUp(GitHubTest):
    def lines(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), mock.patch.object(config, "ROOT", self.root):
            self.ready = check.run(self.settings)
        return said.getvalue().splitlines()

    def test_everything_in_place(self):
        with mock.patch.multiple(voice, speak=lambda word: (b"sound", "audio/wav"), voices=lambda text="": ["gemini"],
                                 ears=lambda: ["openai"], transcribe=lambda *a: "שלום."):
            calls, pull_requests, talking, _ = self.lines()
        self.assertTrue(self.ready)
        for line in (calls, pull_requests, talking):
            self.assertIn("ready", line)
        self.assertIn("gemini said שלום, openai heard שלום.", talking)

    def test_what_is_missing_says_what_to_do(self):
        self.settings.provider = "anthropic"
        with mock.patch.dict("os.environ", ELEVENLABS_API_KEY="", GEMINI_API_KEY="", OPENAI_API_KEY=""), \
                mock.patch.object(check.sys, "version_info", (3, 9)), \
                mock.patch.object(check.pulls.shutil, "which", return_value=None):
            calls, pull_requests, talking, needed = self.lines()
        self.assertFalse(self.ready)
        self.assertRegex(calls, "not yet .*Python 3.9 is too old.*python.org")
        self.assertRegex(pull_requests, "not yet .*https://cli.github.com")
        self.assertRegex(talking, "not yet .*Set ELEVENLABS_API_KEY or GEMINI_API_KEY in .env")
        self.assertIn("Only calls are needed", needed)

    def test_every_example_setting_can_be_switched_on(self):
        example = (config.ROOT / ".env.example").read_text(encoding="utf-8")
        path = self.folder() / ".env"
        path.write_text(re.sub("^# (?=[A-Z_]+=)", "", example, flags=re.M), encoding="utf-8")
        with mock.patch.dict("os.environ", {}, clear=True):
            config.load_dotenv(path)
            found = config.load()
        self.assertEqual((found.provider, found.max_run_cost, found.max_cost, found.workers),
                         ("openai", 10, 0.5, 2))
