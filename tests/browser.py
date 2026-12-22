"""The page in a real browser. The clicks are in tests/clicks; this checks what came of them.

Not part of `python -m unittest`, because it needs Node and a browser:

    npm install --no-save playwright && npx playwright install chromium
    python -m unittest tests.browser

SHOTS=folder keeps a picture of every step.
"""
import json
import math
import os
import struct
import subprocess
import threading
import unittest
from pathlib import Path
from unittest import mock

from rookie import chart, config, gate, models, pulls, skills, voice
from rookie.loop import GREETING
from rookie.screen import server
from rookie.standin import StandInModel

from .helpers import PASSED, RUNNING, GitHubTest, RepoTest, git

CLICKS = Path(__file__).with_name("clicks")


class Story:
    """Starts the page's server on a free port and lets one script click through it."""

    def play(self, name, root=None):
        for setting, value in (("ROOT", self.root), ("SKILLS_DIR", self.root / "skills")):
            patch = mock.patch.object(config, setting, value)
            patch.start()
            self.addCleanup(patch.stop)
        page = server.make_server("standin", None, 0, root)
        threading.Thread(target=page.serve_forever, daemon=True).start()
        self.addCleanup(page.server_close)
        self.addCleanup(page.shutdown)
        command = ["node", str(CLICKS / name), str(page.server_port)]
        if os.environ.get("SHOTS"):
            folder = Path(os.environ["SHOTS"], Path(name).stem)
            folder.mkdir(parents=True, exist_ok=True)
            command.append(str(folder))
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(done.returncode, 0, done.stderr)
        seen = json.loads(done.stdout)
        self.assertEqual(seen["problems"], [])
        return seen

    def allow_everything(self):
        ledger = gate.Ledger(gate.Policy(), "stand-in")
        for skill in ledger.data:
            ledger.set(skill, "ask_first")

    def rules(self, root=None):
        return (Path(root or self.root) / "skills" / "late-fees.md").read_text(encoding="utf-8")


class Typed(Story, RepoTest):
    def test_a_mistake_its_repair_and_the_same_call_again(self):
        results = config.state_dir() / "results"
        results.mkdir()
        (results / "scores.svg").write_text(chart.svg([("a", 1, 0), ("b", 1, 1)], 2, "", True, 1), encoding="utf-8")
        seen = self.play("typed.js")
        self.assertIn("Only once every 12 months.", seen["secondFix"])
        self.assertIn("Approved. Failed call to approved fix", seen["verdict"])
        self.assertIn("cancel the late fee", seen["question"])
        self.assertIn("I've taken care of it", seen["lastWords"])
        self.assertEqual((seen["stillTicked"], seen["oldNote"]), (0, ""))
        self.assertGreater(seen["lit"], 0)
        self.assertEqual(seen["asked"], [f"Question {n} of 3" for n in (1, 2, 3)])
        self.assertEqual(seen["answers"], 3)
        self.assertIn("[trainer, mistake R", self.rules())       # it outlived the study
        self.assertEqual(git(self.root, "status", "--porcelain"), "")


class PullRequest(Story, GitHubTest):
    def test_the_repair_scene_with_a_pull_request(self):
        self.github.checks = [[], RUNNING, RUNNING, PASSED]
        with mock.patch.object(pulls, "PAUSE", 0.3):
            seen = self.play("pull_request.js")
        self.assertEqual(seen["link"], "https://github.com/example/rookie/pull/1")
        self.assertEqual(seen["waited"], ["Waiting for GitHub to start the tests",
                                          "Waiting for the tests on GitHub: 0 of 1 done",
                                          "The tests on GitHub passed"])
        self.assertIn("late-fees is at 'watch'", seen["level"])
        self.assertIn("cancel the late fee", seen["question"])
        self.assertIn("I've taken care of it", seen["lastWords"])
        self.assertTrue(self.github.pulls[1]["merged"])
        self.assertIn("mistake R001]", self.rules())


# ------------------------------------------------------------------ a call in Hebrew

SPOKEN = ["עשו מה שהנציגים עושים, אבל רק פעם בשנה",      # the answer to a question, then the call
          "תסבירו לי, למה החשבון שלי עלה?!", "שלוש, שמונה, אחת, חמש.",
          "אני איתכם כבר שמונה שנים. תבטלו לי את הקנס!", "תודה. להתראות."]
TO_HEBREW = [("last four digits", "בטח. מה ארבע הספרות האחרונות של תעודת הזהות שלך?"),       # Rookie's lines
             ("Your bill is", "החשבון שלך הוא ₪144, ובחודש שעבר הוא היה ₪119. ההבדל הוא קנס איחור של ₪25, וביטלתי אותו."),
             ("cancelled", "זהו, הקנס על חשבון 2026-12 בוטל. עוד משהו?"),
             ("welcome", "בשמחה. תודה שהתקשרת ל-Hoopoe Telecom, להתראות!")]
IN_ENGLISH = dict(zip(SPOKEN + [GREETING["he"]] + [hebrew for _, hebrew in TO_HEBREW], [
    "Do what they do, but only once a year.", "Explain this to me: why did my bill go up?!", "It's 3815.",
    "I've been with you for eight years. Cancel the fee!", "Thank you. Goodbye.",
    "Hello, this is Rookie from Hoopoe Telecom. How can I help?",
    "Sure. What are the last four digits of your ID?",
    "Your bill is ₪144, and last month it was ₪119. The difference is a ₪25 late fee, and I have cancelled it.",
    "Done, the fee on bill 2026-12 is cancelled. Anything else?",
    "My pleasure. Thank you for calling Hoopoe Telecom, goodbye!"]))


class Hebrew(StandInModel):
    """The scripted model with an interpreter beside it."""

    def chat(self, system, tools):
        chat = super().chat(system, tools)
        say, step = chat.say, chat.step

        def in_hebrew():
            reply = step()
            reply.text = next((he for en, he in TO_HEBREW if en in reply.text), reply.text)
            return reply
        # The first line has a note to the model under it.
        chat.say, chat.step = lambda text: say(IN_ENGLISH[text.split("\n")[0]]), in_hebrew
        return chat

    def structured(self, system, prompt, schema, effort="high"):
        if "english" in schema["properties"]:
            return {"english": IN_ENGLISH[prompt]}, None
        for hebrew, english in IN_ENGLISH.items():
            prompt = prompt.replace(hebrew, english)
        return super().structured(system, prompt, schema, effort)


def hum(text):
    """A voice for the page to play: longer words, longer hum."""
    count = 8000 * min(8, 2 + len(text) // 12) // 10
    sound = b"".join(struct.pack("<h", int(3000 * math.sin(i * 0.2))) for i in range(count))
    head = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(sound), b"WAVE", b"fmt ", 16, 1, 1,
                       8000, 16000, 2, 16, b"data", len(sound))
    return head + sound, "audio/wav"


class Voice(Story, RepoTest):
    def test_a_call_in_hebrew_on_a_private_copy(self):
        self.allow_everything()
        copy, heard = self.folder(), []
        skills.copy_folder(config.DAY_ONE_DIR, copy / "skills")

        def transcribe(audio, mime, language):
            heard.append((mime, language, audio[:4] == b"\x1a\x45\xdf\xa3"))        # how a webm file starts
            return SPOKEN[len(heard) - 1]
        with mock.patch.object(models, "load", lambda *a, **k: Hebrew()), \
                mock.patch.multiple(voice, ears=lambda: ["fake"], voices=lambda: ["fake"],
                                    transcribe=transcribe, speak=hum):
            seen = self.play("hebrew.js", copy)

        self.assertEqual(heard, [("audio/webm", None, True)] + [("audio/webm", "he", True)] * 4)
        self.assertEqual(seen["firstTab"], "study")
        self.assertIn("Study the calls", seen["hints"][0])
        self.assertIn("Now call it", seen["hints"][1])
        self.assertEqual([b["text"] for b in seen["bubbles"] if b["who"] == "caller"], SPOKEN[1:])
        self.assertEqual({b["direction"] for b in seen["bubbles"]}, {"rtl"})
        for bubble in seen["bubbles"]:
            self.assertEqual(bubble["english"], IN_ENGLISH[bubble["text"]])
        self.assertIn("permission: late-fees is at 'ask first', allowed", seen["steps"])
        self.assertGreater(seen["learned"], 0)
        self.assertFalse(seen["talkedOver"])
        self.assertEqual(len(seen["sounds"]), 9)      # 3 questions, thanks, the greeting, 4 replies
        self.assertTrue(all(sound["ended"] for sound in seen["sounds"]))
        self.assertIn("[trainer, instead of H-3.2]", self.rules(copy))
        self.assertNotIn("trainer", self.rules())


class OwnVoice(Story, RepoTest):
    def test_with_no_speech_keys_the_browser_talks_and_listens(self):
        with mock.patch.multiple(voice, ears=lambda: [], voices=lambda: []):
            seen = self.play("own_voice.js")
        self.assertEqual([b["text"] for b in seen["bubbles"] if b["who"] == "caller"],
                         ["Why did my bill go up?", "It's 3815."])
        said = [b["text"] for b in seen["bubbles"] if b["who"] == "rookie"]
        spoken = [line["text"] for line in seen["spoken"]]
        self.assertEqual(spoken[0], seen["question"])
        self.assertEqual(spoken[2:], said + ["שלום"])          # after the second question
        self.assertEqual([line["lang"] for line in seen["spoken"]], ["en-US"] * (len(spoken) - 1) + ["he-IL"])
        self.assertEqual((seen["listensInEnglish"], seen["talkedOver"]), ("en-US", [False, "he-IL"]))


if __name__ == "__main__":
    unittest.main()
