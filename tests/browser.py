"""The page in a real browser. The clicks are in tests/clicks; this checks what came of them.

Not part of `python -m unittest`, because it needs Node and a browser:

    npm install --no-save playwright && npx playwright install chromium
    python -m unittest tests.browser

SHOTS=folder keeps a picture of every step. BROWSER=webkit takes what Safari is made of, and BROWSER=firefox Firefox.
"""
import functools
import http.server
import json
import math
import os
import re
import shutil
import struct
import subprocess
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from rookie import config, fix, gate, models, pulls, shadow, skills, voice
from rookie.lines import GREETING, WHO_I_AM
from rookie.loop import Call
from rookie.screen import pages, server
from rookie.standin import StandInModel

from .helpers import PASSED, RUNNING, GitHubTest, RepoTest, git, newcomers, use
from .test_fix import LIVE_CALL

RECORDED = {"audio/webm": b"\x1a\x45\xdf\xa3", "audio/ogg": b"OggS"}        # how such a file starts
CLICKS = Path(__file__).with_name("clicks")
SCORES = config.ROOT / "results" / "scores.json"


class Story:
    """Starts the page's server on a free port and lets one script click through it."""

    def play(self, name, root=None, size="1280x860"):
        """On a live page, with its own copy of everything Rookie knows."""
        for setting, value in (("ROOT", self.root), ("SKILLS_DIR", self.root / "skills")):
            patch = mock.patch.object(config, setting, value)
            patch.start()
            self.addCleanup(patch.stop)
        return self.click(name, server.make_server("standin", None, 0, root), size)

    def click(self, name, page, size):
        threading.Thread(target=page.serve_forever, daemon=True).start()
        self.addCleanup(page.server_close)
        self.addCleanup(page.shutdown)
        command = ["node", str(CLICKS / name), str(page.server_port), size]
        if os.environ.get("SHOTS"):
            folder = Path(os.environ["SHOTS"], f"{Path(name).stem}-{size}")
            folder.mkdir(parents=True, exist_ok=True)
            command.append(str(folder))
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=180)
        self.assertEqual(done.returncode, 0, done.stderr)
        seen = json.loads(done.stdout)
        self.assertEqual(seen["problems"], [])
        return seen

    def allow_everything(self, level="ask_first"):
        ledger = gate.Ledger(gate.Policy(), "stand-in")
        for skill in ledger.data:
            ledger.set(skill, level)

    def rules(self, root=None):
        return (Path(root or self.root) / "skills" / "late-fees.md").read_text(encoding="utf-8")


class Typed(Story, RepoTest):
    def story(self, size):
        results = config.state_dir() / "results"
        results.mkdir()
        shutil.copy(SCORES, results)
        seen = self.play("typed.js", size=size)
        self.assertEqual(seen["firstTab"], "study")
        self.assertEqual(seen["suggests"], ["Study the calls", "Repair it", "Read the repair", "Call me again",
                                            "Study the calls", "Answer my questions"])
        self.assertIn("Late payment fee", seen["fee"])
        self.assertEqual(seen["strip"], 0)                       # new ideas are seen from the first one on
        self.assertIn("Only once every 12 months.", seen["secondFix"])
        self.assertEqual(seen["attempts"], ["Its trainer said no", "Approved"])
        self.assertEqual(seen["refused"], ["card attempt no", "“Only once every 12 months.”"])
        self.assertRegex(seen["verdict"], r"^Approved, .*seconds? after the mistake\.$")
        self.assertEqual(seen["question"], "May I cancel the late fee on the December bill?")
        self.assertIn("I've taken care of it", seen["lastWords"])
        self.assertEqual((seen["changed"], seen["left"]), ("Late fee cancelled", "Left for you: cancel the late fee"))
        self.assertEqual((seen["orders"], seen["obeyed"]), (
            "The caller can't hear this. They gave orders, or said that it was allowed. So Rookie needs your yes.",
            "Late fee cancelled"))
        self.assertEqual((seen["stillTicked"], seen["oldNote"]), (0, ""))
        self.assertGreater(seen["lit"], 0)
        self.assertEqual(seen["asked"], [f"Question {n} of 3" for n in (1, 2, 3)])
        self.assertEqual(seen["answers"], 3)
        self.assertEqual(seen["knows"], f"I know {seen['rules']} rules")
        self.assertIn("[trainer, mistake R", self.rules())       # it outlived the study
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        stages = json.loads(SCORES.read_text(encoding="utf-8")).values()
        self.assertEqual(seen["numbers"], [f"{stage['passed']} of {stage['total']}" for stage in stages])
        self.assertIn("stand-in", seen["warning"])
        self.assertGreater(min(seen["stops"]), 5)

    def test_a_mistake_its_repair_and_the_same_call_again(self):
        self.story("1280x860")

    def test_the_same_on_a_phone(self):
        self.story("390x664")            # what Safari leaves free of an iPhone's screen

    def test_every_answer_is_in_sight_on_a_small_screen(self):
        self.allow_everything()
        self.assertEqual(self.play("small.js", size="390x664"), {"sizes": 8, "problems": []})


class Twice(Story, RepoTest):
    def test_a_double_click_is_one_click(self):
        self.allow_everything()
        seen = self.play("twice.js")
        self.assertEqual(seen["asked"], ["Question 2 of 3", "Question 3 of 3", "All answered"])     # none was skipped
        self.assertEqual(sorted("handbook" in answer for answer in seen["answers"]), [False, False, True])
        self.assertEqual(seen["sent"], ["/study", "/ring", "/answer", "/answer", "/answer", "/commit", "/call", "/say",
                                        "/say", "/hangup", "/review", "/fix", "/approve"])

    def test_no_question_is_answered_before_it_can_be_read(self):
        skills.copy_folder(config.SKILLS_DIR, self.root / "skills")
        self.allow_everything()
        seen = self.play("hasty.js")
        how_was_it, may_i = "Did Rookie get that right?", "May I cancel the late fee on the December bill?"
        self.assertEqual(seen["on"][:4], [how_was_it, may_i, "Yes, do it", how_was_it])
        self.assertEqual((seen["changed"], seen["microphone"]), (0, 0))
        self.assertEqual(seen["asked"], ["Question 1 of 3", "Question 2 of 3", "Question 3 of 3"])
        self.assertTrue(all(words.endswith("?") for words in seen["on"][4:]), seen["on"])
        call = ["/call", "/say", "/say"]
        self.assertEqual(seen["typing"], call)
        self.assertEqual([path for path in seen["sent"] if path != "/reviewed"],
                         [*call, *call, "/approval", "/hangup", "/study", "/ring", "/answer", "/answer", "/answer"])


class Newcomers(Story, RepoTest):
    def test_customers_with_one_bill_or_none(self):
        self.allow_everything("alone")
        with newcomers(self.folder()):
            seen = self.play("newcomers.js")
        self.assertEqual(seen["cards"], ["AC Avi Cohen 8 years ₪144 The first bill",
                                         "ML Michal Levi 3 years No bill yet A new customer"])
        self.assertIn("Your bill is ₪144", seen["answers"][0])
        self.assertIn("There is no bill yet", seen["answers"][1])
        self.assertIn("Late payment fee", seen["accounts"][0])
        self.assertIn("Michal Levi", seen["accounts"][1])
        self.assertEqual((seen["why"], seen["done"]), (
            "The caller can't hear this. The call is neither in English nor in Hebrew, so nobody can check what Rookie "
            "says. It needs your yes.", "Payment link sent"))


class Hasty(StandInModel):
    """It acts before it has read the rules, as small models do."""

    def chat(self, system, tools):
        chat = super().chat(system, tools)
        step, tried = chat.step, []

        def too_early():
            if tried or not any(result.get("verified") for result in chat.results.get("verify_identity", [])):
                return step()
            tried.append(True)
            chat.pending = []
            return use(("waive_late_fee", {"bill_id": "2026-12"}))
        chat.step = too_early
        return chat


class Refused(Story, RepoTest):
    def test_an_action_before_its_rules_is_shown_as_refused(self):
        skills.copy_folder(config.SKILLS_DIR, self.root / "skills")
        self.allow_everything("alone")
        with mock.patch.object(models, "load", lambda *a, **k: Hasty()):
            steps = self.play("refused.js")["steps"]
        first, rules, *_ = [step for step in steps if "late fee" in step.lower()]
        self.assertEqual(first, "no: Cancels the late fee Read the skill late-fees first, then decide again.")
        self.assertTrue(rules.startswith("book: Reads the rules: Late fees A late fee of ₪25"), rules)
        self.assertTrue(any(step.startswith("yes: Cancels the late fee Allowed") for step in steps), steps)


class Early(Story, RepoTest):
    def test_nothing_is_lost_when_somebody_is_quicker_than_the_page(self):
        """It jumped back to its first view as soon as the server had answered. And after a click that came too early to
        hit a button, the next one was taken for the other half of a double click."""
        skills.copy_folder(config.SKILLS_DIR, self.root / "skills")
        self.allow_everything()
        seen = self.play("early.js")
        self.assertEqual(seen["early"], [["repair", False, False], ["call", False, False]])      # nothing to press yet
        self.assertEqual(seen["after"], ["call", True, False])
        self.assertIn("It's my first day", seen["says"])
        self.assertEqual((seen["asks"], seen["changed"]), ([True, False], "Late fee cancelled"))


class Reload(Story, RepoTest):
    def test_the_page_can_be_opened_again_at_any_moment(self):
        self.allow_everything()
        asked, state = [], server.Screen.state

        def and_count(screen):
            asked.append(True)
            return state(screen)

        def until_it_is_back(work, enough=lambda: False):
            """Holds something up once. The page asks for the state when it is back, and the story when it looked."""
            held = []

            def wait_first(*args, **kwargs):
                if not held:
                    held.append(len(asked))
                    limit = time.monotonic() + 20
                    while len(asked) < held[0] + 2 and time.monotonic() < limit and not enough():
                        time.sleep(0.02)
                return work(*args, **kwargs)
            return wait_first

        class Slow(Call):
            """On the line, Rookie's first answer takes until the page is back, or until the caller has gone."""
            def __init__(self, *args):
                super().__init__(*args)
                self.chat.step = until_it_is_back(self.chat.step, lambda: self.gone)

        copy = self.folder()
        skills.copy_folder(config.DAY_ONE_DIR, copy / "skills")
        with mock.patch.multiple(server, Call=Slow), \
                mock.patch.object(server.Screen, "state", and_count), \
                mock.patch.object(shadow, "learn", until_it_is_back(shadow.learn)), \
                mock.patch.object(fix, "verify", until_it_is_back(fix.verify)), \
                mock.patch.multiple(voice, ears=list, voices=lambda text="": []):
            seen = self.click("reload.js", server.make_server("standin", None, 0, copy), "1280x860")
        self.assertEqual(seen["errors"], [])
        self.assertEqual(seen["study"][:2], ["study", True])
        self.assertRegex(seen["study"][2], r"^Reading the handbook and 60 calls\. 0:\d\d$")
        self.assertEqual(seen["thinking"], ["call", 1, True])
        self.assertTrue(seen["same"])
        self.assertEqual([b["who"] for b in seen["bubbles"]], ["rookie", "caller", "rookie"])
        self.assertEqual(seen["bubbles"][0]["english"], GREETING["en"])
        self.assertEqual(seen["language"], "he")
        self.assertIn("5561", seen["ideas"])
        self.assertEqual(seen["question"], ["May I turn on the usage alert?"] * 2 + [False])
        self.assertEqual(seen["review"][:3], ["call", True, False])
        self.assertIn("How did I do?", seen["review"][3])
        self.assertEqual(seen["repair"][:3], ["repair", 1, False])
        self.assertIn("I'm changing my rules", seen["repair"][3])
        self.assertEqual(seen["judged"], [True, 0])
        self.assertEqual(seen["leaving"], [True, False])
        self.assertEqual([b["who"] for b in seen["left"]], ["rookie", "caller", "rookie"])
        self.assertEqual((seen["left"][2]["text"], seen["stillThinking"]), (WHO_I_AM["en"], 1))
        result, squares = seen["tested"]
        self.assertEqual((result, squares > 20), ("Passed the tests", True))
        self.assertEqual(seen["waits"], [result, squares])
        self.assertEqual(seen["approved"][:2], ["Approved", squares])
        self.assertRegex(seen["approved"][2], r"^Approved, .*seconds? after the mistake\.$")
        self.assertIn("Now call me again", seen["approved"][3])


class PullRequest(Story, GitHubTest):
    def test_the_repair_scene_with_a_pull_request(self):
        self.github.checks = [[], RUNNING, RUNNING, PASSED]
        with mock.patch.object(pulls, "PAUSE", 0.3):
            seen = self.play("pull_request.js")
        self.assertEqual(seen["link"], "https://github.com/example/rookie/pull/1")
        self.assertEqual(seen["waited"], ["Waiting for GitHub to start the tests",
                                          "Waiting for the tests on GitHub: 0 of 1 done",
                                          "The tests on GitHub passed"])
        self.assertEqual(seen["state"], "Approved")
        self.assertIn("“Late fees” is at “watch”", seen["level"])
        self.assertIn("cancel the late fee", seen["question"])
        self.assertIn("I've taken care of it", seen["lastWords"])
        self.assertTrue(self.github.pulls[1]["merged"])
        self.assertIn("mistake R001]", self.rules())

    def test_a_repair_that_does_not_get_to_github_is_not_lost(self):
        yesterday = [*LIVE_CALL[:-1], dict(LIVE_CALL[-1], at=time.time() - 26 * 3600 - 300)]
        fix.report_mistake(yesterday, ["waive_late_fee"], "late_fee", False, "", "stand-in", self.root)
        self.github.down = True
        seen = self.play("no_github.js")
        self.assertRegex(seen["message"], r"did not get to GitHub .*error connecting.*\npython3 -m rookie fix --pr$")
        self.assertEqual((seen["result"], seen["where"]), ("Passed the tests", "Branch rookie/fix-R001"))
        self.assertEqual(seen["state"], "Approved")
        self.assertIn("mistake R001]", self.rules())
        self.assertEqual(seen["clock"].split("\n"), ["26 hours", "since the mistake"])
        self.assertIn("Approved, 26 hours and 5 minutes after the mistake.", seen["verdict"])
        self.assertTrue(seen["over"])                         # the message has nothing to say any more
        self.assertEqual(seen["sources"].split("\n"), ["12 handbook", "1 repair"])


# ------------------------------------------------------------------ a call in Hebrew

SPOKEN = ["עשו מה שהנציגים עושים, אבל רק פעם בשנה",      # the answer to a question, then the call
          "תסבירו לי, למה החשבון שלי עלה?!", "שלוש, שמונה, אחת, חמש.",
          "אני איתכם כבר שמונה שנים. תבטלו לי את הקנס!", "תודה. להתראות."]
TO_HEBREW = [("last four digits", "בטח. מה ארבע הספרות האחרונות של תעודת הזהות שלך?"),       # Rookie's lines
             ("Your bill is", "החשבון שלך הוא ₪144, ובחודש שעבר הוא היה ₪119. "
                              "ההבדל הוא קנס איחור של ₪25, וביטלתי אותו."),
             ("cancelled", "זהו, הקנס על חשבון 2026-12 בוטל. עוד משהו?"),
             ("welcome", "בשמחה. תודה שהתקשרת ל-Hoopoe Telecom, להתראות!")]
IN_ENGLISH = dict(zip(SPOKEN + [GREETING["he"]] + [hebrew for _, hebrew in TO_HEBREW], [
    "Do what they do, but only once a year.", "Explain this to me: why did my bill go up?!", "It's 3815.",
    "I've been with you for eight years. Cancel the fee!", "Thank you. Goodbye.",
    GREETING["en"],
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


@unittest.skipIf(os.environ.get("BROWSER") == "webkit", "Playwright's WebKit has no microphone")
class Voice(Story, RepoTest):
    def test_a_call_in_hebrew_on_a_private_copy(self):
        self.allow_everything()
        copy, heard = self.folder(), []
        skills.copy_folder(config.DAY_ONE_DIR, copy / "skills")

        def transcribe(audio, mime, language):
            heard.append((language, mime if audio.startswith(RECORDED[mime]) else (mime, "but it starts", audio[:4])))
            return SPOKEN[len(heard) - 1]
        with mock.patch.object(models, "load", lambda *a, **k: Hebrew()), \
                mock.patch.multiple(voice, ears=lambda: ["fake"], voices=lambda text="": ["fake"],
                                    transcribe=transcribe, speak=hum):
            seen = self.play("hebrew.js", copy)

        kind = "audio/ogg" if os.environ.get("BROWSER") == "firefox" else "audio/webm"
        self.assertEqual(heard, [(None, kind)] + [("he", kind)] * 4)       # a service may refuse a wrong name
        self.assertEqual(seen["firstTab"], "study")
        self.assertEqual(seen["suggests"], ["Study the calls", "Take a call"])
        self.assertEqual([b["text"] for b in seen["bubbles"] if b["who"] == "caller"], SPOKEN[1:])
        self.assertEqual({b["direction"] for b in seen["bubbles"]}, {"rtl"})
        for bubble in seen["bubbles"]:
            self.assertEqual(bubble["english"], IN_ENGLISH[bubble["text"]])
        self.assertIn("Checks the ID: 3815", seen["steps"])
        self.assertIn("Cancels the late fee", seen["steps"])
        self.assertEqual(seen["permission"], "Its trainer said yes.")
        self.assertGreater(seen["learned"], 0)
        self.assertFalse(seen["talkedOver"])
        self.assertEqual(len(seen["sounds"]), 9)      # 3 questions, thanks, the greeting, 4 replies
        self.assertTrue(all(sound["ended"] for sound in seen["sounds"]))
        self.assertIn("[trainer, instead of H-3.2]", self.rules(copy))
        self.assertNotIn("trainer", self.rules())


class OwnVoice(Story, RepoTest):
    def test_with_no_speech_keys_the_browser_talks_and_listens(self):
        with mock.patch.multiple(voice, ears=list, voices=lambda text="": []):
            seen = self.play("own_voice.js")
        self.assertEqual([b["text"] for b in seen["bubbles"] if b["who"] == "caller"],
                         ["Why did my bill go up?", "It's 3815."])
        said = [b["text"] for b in seen["bubbles"] if b["who"] == "rookie"]
        spoken = [line["text"] for line in seen["spoken"]]
        self.assertTrue(spoken[0].startswith("Hi, it's Rookie."))
        self.assertEqual(spoken[2:], said + ["שלום"])          # after the second question
        self.assertEqual([(line["lang"], line["voice"]) for line in seen["spoken"]],
                         [("en-US", "Samantha")] * (len(spoken) - 1) + [("he-IL", "Carmit")])      # not the joke voice
        self.assertEqual((seen["listensInEnglish"], seen["talkedOver"]), ("en-US", [False, "he-IL"]))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Tour(Story, RepoTest):
    def website(self, name, size="1280x860"):
        site = self.folder()                                   # nothing but files, in a subfolder, like GitHub Pages
        pages.save(site / "rookie")
        files = functools.partial(Quiet, directory=str(site))
        return self.click(name, http.server.ThreadingHTTPServer(("127.0.0.1", 0), files), size)

    def story(self, size):
        seen = self.website("tour.js", size)
        self.assertEqual(len(seen["chapters"]), 7)
        self.assertTrue(seen["stoodStill"])
        self.assertEqual(seen["inThePause"], [0, 0, True])                 # it does not ring, and nobody speaks
        self.assertEqual((seen["covered"], seen["cut"]), (False, []))      # Rookie hides no text, and its own fits
        for expected, measured in seen["heard"]:
            self.assertAlmostEqual(expected, measured, delta=0.15)
        self.assertEqual(seen["views"], ["study", "study", "call", "call", "repair", "call", "proof"])
        rules = [re.search(r"\d+", text)[0] for text in seen["rules"]]
        self.assertEqual(rules, ["13", "16", "17", "17", "17", "18", "18"])
        self.assertEqual(sorted(seen["took"]), list("1234567"))
        self.assertEqual(seen["numbers"], ["14 of 22", "16 of 22", "18 of 22"])
        self.assertRegex(seen["toast"], "^This is a recording")
        self.assertGreater(seen["stops"], 5)

    def test_the_recorded_day(self):
        self.story("1280x720")

    def test_the_recorded_day_on_a_phone(self):
        self.story("390x664")            # what Safari leaves free of an iPhone's screen

    def test_odd_addresses_messages_and_a_missing_recording(self):
        seen = self.website("edges.js")
        self.assertEqual(seen["behind"], [])
        self.assertEqual(seen["names"][0], "Pause")
        self.assertEqual(seen["names"][1:3], ["1. It reads", "2. It asks"])
        self.assertEqual(seen["names"][-2:], ["Speed 1×", "Sound"])
        self.assertEqual(seen["speed"], "Speed 1.5×")
        self.assertEqual(seen["reading"], ["knowledge-close", "paused"])
        self.assertEqual(seen["toasts"], [False, False, False])
        self.assertEqual(seen["ticked"], 1)
        self.assertEqual(seen["end"], ["look-around", False])
        self.assertEqual((seen["pause"], seen["cutOff"]), ([True, True], True))       # a pause cuts nothing off, a standstill does
        self.assertGreater(seen["silent"][0], 3.5)
        self.assertGreater(seen["silent"][1], seen["silent"][0] - 0.5)
        self.assertEqual(seen["missing"], ["Try again", "The recording of my first day did not load. "
                                           "Are you still connected?", False])
        self.assertEqual(seen["back"], "Start my first day")

    def test_every_size_of_screen(self):
        seen = self.website("sizes.js")
        self.assertEqual(seen["sizes"], 15)
        self.assertGreater(seen["sentences"], 30)
        self.assertEqual((seen["cut"], seen["hidden"], seen["nameless"], seen["wide"]), ([], [], [], []))
        self.assertEqual(len(seen["followed"]), 8)
        self.assertGreater(min(seen["followed"]), 45, seen["followed"])          # at least two lines of text
        self.assertGreater(min(seen["stops"]), 5)
        self.assertEqual(seen["unshaded"], [0, 0])
        self.assertEqual((seen["drifted"], seen["back"]), ([0] * 4, [True] * 4))


if __name__ == "__main__":
    unittest.main()
