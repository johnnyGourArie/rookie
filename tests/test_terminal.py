"""What a person sees in the terminal: the welcome, the recorded day, a typed call and a repair."""
import contextlib
import functools
import io
import json
import os
import re
import select
import shutil
import subprocess
import sys
import time
import types
import unittest
from unittest import mock

from rookie import __main__ as command
from rookie import ask, config, console, gate, models, replay, shadow, skills, terminal, words
from rookie.screen import pages
from rookie.standin import StandInModel

from .helpers import RepoTest, customer, git, newcomers, program, trained


class Terminal(RepoTest):
    """`shown` holds all that a command printed, and `ended` how it ended."""

    def setUp(self):
        super().setUp()
        plain = mock.patch.multiple(console, COLORS=False, WATCHED=False)
        plain.start()
        self.addCleanup(plain.stop)

    @contextlib.contextmanager
    def typing(self, *lines):
        """Somebody types these answers, one after the other, and then has nothing more to say."""
        said, waiting, self.shown, self.ended = io.StringIO(), list(lines), "", 0

        def type_in(prompt=""):
            said.write(prompt)
            if not waiting:
                raise EOFError
            said.write(waiting[0] + "\n")
            return waiting.pop(0)
        try:
            with contextlib.redirect_stdout(said), mock.patch("builtins.input", type_in):
                yield
        except SystemExit as end:
            self.ended = end.code
            said.write(end.code if isinstance(end.code, str) else "")
        self.shown = said.getvalue()
        self.assertEqual(waiting, [], self.shown)

    def rookie(self, *argv, typed=()) -> str:
        with self.typing(*typed):
            command.main(list(argv))
        return self.shown


@unittest.skipIf(os.name == "nt", "Python has no pretend terminal on Windows")
class TypedAhead(RepoTest):
    def test_the_callers_next_line_is_not_the_trainers_yes(self):
        """In a real terminal, because only that one keeps what is typed before anybody asks for it."""
        import pty
        ledger = gate.Ledger(gate.Policy(), "stand-in")
        ledger.set("late-fees", "ask_first")
        home = self.folder()
        program(home)
        trained(home / "skills")
        here, there = pty.openpty()
        rookie = subprocess.Popen([sys.executable, "-m", "rookie", "chat"], stdin=there, stdout=there, stderr=there,
                                  cwd=home, env={**os.environ, "ROOKIE_PROVIDER": "standin", "NO_COLOR": "1"})
        for ends in (functools.partial(os.close, here), functools.partial(os.close, there), rookie.wait, rookie.kill):
            self.addCleanup(ends)                     # the last one first
        shown = ""

        def read(until, seconds=20):
            nonlocal shown
            end = time.monotonic() + seconds
            while until not in " ".join(shown.split()) and time.monotonic() < end:
                if select.select([here], [], [], 0.1)[0]:
                    shown += os.read(here, 4096).decode("utf-8", "replace")
            return until in " ".join(shown.split())           # the lines may be short
        self.assertTrue(read("How can I help?"), shown)
        os.write(here, b"There's an extra charge on my bill. What is it?\n")
        self.assertTrue(read("four digits of your ID"), shown)
        os.write(here, b"3815\nYes, thank you\n")
        self.assertTrue(read("[y/N]"), shown)
        self.assertFalse(read("Cancels the late fee", 1), shown)          # it waits for a person
        os.write(here, b"yes\n")
        self.assertTrue(read("Cancels the late fee"), shown)


class OnlyAYes(Terminal):
    def test_a_line_that_only_begins_like_a_yes_is_none(self):
        for line, meant in {"y": True, "Yes, do it": True, "OK.": True, "כן": True, "n": False, "": False,
                            "You know what, leave it": False, "Yesterday I paid it": False}.items():
            with self.typing(line):
                self.assertIs(console.yes("May I cancel the late fee?", False), meant, line)
        with self.typing(""):
            self.assertTrue(console.yes("Did Rookie get that right?"))        # Enter alone means the capital letter

    def test_what_was_typed_too_early_is_forgotten_on_windows_too(self):
        keys, keyboard = list("yes\r"), io.StringIO()
        keyboard.isatty = lambda: True
        windows = types.SimpleNamespace(kbhit=lambda: bool(keys), getwch=lambda: keys.pop(0))
        with mock.patch.multiple(console, create=True, termios=None, msvcrt=windows), \
                mock.patch.object(sys, "stdin", keyboard), self.typing(""):
            self.assertFalse(console.yes("May I cancel the late fee?", False))
        self.assertEqual(keys, [])


class FirstVisit(Terminal):
    def test_without_a_command_it_says_where_to_start(self):
        self.assertIn(f"{config.COMMAND} tour", self.rookie())
        self.assertIn(f"{config.COMMAND} check", self.shown)
        self.assertLessEqual(max(map(len, self.shown.splitlines())), 100)

    def test_every_command_is_in_the_overview_and_explains_itself(self):
        overview = self.rookie("--help")
        for name in command.ABOUT:
            self.assertRegex(overview, rf"\n    {name}\s+\S")
            self.assertIn(f"{config.COMMAND} {name}", self.rookie(name, "--help"))
            self.assertEqual(self.ended, 0)

    def test_a_typo_gets_a_hint(self):
        self.assertIn(f"Did you mean this?  {config.COMMAND} tour", self.rookie("tuor"))
        self.assertIn(f"All of them:  {config.COMMAND} --help", self.rookie("xyz"))

    def test_without_a_model_there_are_three_ways_on(self):
        with mock.patch.dict(sys.modules, anthropic=None):          # as if it was never installed
            for name in ("check", "chat", "learn"):
                shown = self.rookie(name, "--provider", "anthropic")
                self.assertEqual(self.ended, 1)
                for way in models.ways():
                    self.assertIn(way["title"], shown)
                    for line in way["commands"]:
                        self.assertIn(line, shown)
                self.assertNotIn("Traceback", shown)

    def test_a_command_to_type_is_never_broken_over_two_lines(self):
        command = "python3 -m pip install -r requirements.txt"
        for columns in (30, 50, 80, 200):
            with mock.patch.object(console.shutil, "get_terminal_size", return_value=os.terminal_size((columns, 24))):
                shown = console.message(f"Something is missing here. Get it with:  {command}")
            self.assertIn(command, [line.split("  ")[-1] for line in shown.splitlines()])

    def test_a_number_that_makes_no_sense_is_refused(self):
        for argv, why in ((("drill", "--per-kind", "0"), "0 is not a whole number from 1 to 1000"),
                          (("drill", "--per-kind", "-1"), "-1 is not a whole number"),
                          (("exam", "credits", "--calls", "0"), "0 is not a whole number from 1 to 1000"),
                          (("tour", "--port", "99999"), "99999 is not a whole number from 0 to 65535"),
                          (("screen", "--port", "x"), "x is not a whole number")):
            with self.subTest(argv), contextlib.redirect_stderr(io.StringIO()) as said:
                self.rookie(*argv)
                self.assertEqual(self.ended, 2)
                self.assertIn(why, said.getvalue())

    def test_a_port_that_is_taken_is_said_and_not_a_crash(self):
        started = AssertionError("it started all the same")         # and would serve its page for ever
        with pages.make_tour(0) as first, mock.patch.object(pages.Server, "serve_forever", side_effect=started):
            for argv in (("tour",), ("screen", "--provider", "standin")):
                shown = self.rookie(*argv, "--no-browser", "--port", str(first.server_port))
                self.assertIn(f"Port {first.server_port} is not free", shown)

    def test_the_page_and_the_terminal_use_the_same_words(self):
        page = (config.ROOT / "rookie" / "screen" / "words.js").read_text(encoding="utf-8")

        def on_the_page(name):
            inside = re.search(rf"const {name} = \{{(.*?)\}};", page, re.S)[1]
            return dict(re.findall(r'(\w+): "([^"]*)"', inside))
        self.assertEqual(on_the_page("REASONS"), words.REASONS)
        self.assertEqual(on_the_page("KINDS"), words.KINDS)
        self.assertEqual(on_the_page("CHANGES"), {**words.CHANGES, "hand_over": "pass the call to a person"})


class RecordedDay(Terminal):
    def test_a_refused_action_shows_why_and_not_its_rules_again(self):
        rule, first = "Never cancel a late fee.", "Read the skill late-fees first, then decide again."
        with self.typing():
            for event in ({"kind": "tool", "name": "waive_late_fee", "args": {"bill_id": "2026-12"}},
                          {"kind": "skill", "name": "late-fees", "rules": [{"text": rule, "source": "handbook 3.2"}]},
                          {"kind": "result", "name": "waive_late_fee", "result": {"error": f"{first}\n- {rule}"}}):
                console.show(event)
        self.assertEqual(self.shown.count(rule), 1)
        self.assertRegex(self.shown, f"✗ +Cancels the late fee.*\\s+{first}")

    def test_a_customer_of_one_year_is_not_one_of_1_years(self):
        for years, said in ((1, "customer for 1 year, Flex 50GB"), (8, "customer for 8 years, Flex 50GB")):
            holder = {"name": "Noa Peretz", "years_as_customer": years, "plan": "Flex 50GB"}
            with self.typing():
                console.show({"kind": "result", "name": "check_id", "result": {"verified": True, "account": holder}})
            self.assertIn(said, self.shown)

    def test_the_replay_tells_the_whole_story(self):
        story = self.rookie("replay", "--fast")
        parts = ["Rookie's first day, recorded on 22 December 2026", "handbook 3.2", "What it will copy",
                 "What it will not copy", "What it has to ask a person", "Question 3 of 3",
                 "trainer, instead of handbook 3.2", "May I cancel the late fee on the December bill?",
                 "Cancels the late fee on the December bill", "That was the short version"]
        self.assertEqual(sorted(parts, key=story.index), parts)
        self.assertNotRegex(story, r"waive_late_fee|2026-12|\bH-\d")         # what the program says to itself

    def test_a_new_recording_can_be_played(self):
        path = self.folder() / "day.jsonl"
        self.assertIn("events in", self.rookie("record-demo", "--provider", "standin", "--out", str(path)))
        kinds = [json.loads(line)["kind"] for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((kinds.count("chapter"), kinds.count("question"), kinds.count("approval")), (4, 3, 1))
        with self.typing():
            replay.play(path)
        self.assertIn("with the stand-in, a script", self.shown)

    def test_the_stand_in_never_overwrites_the_real_recording(self):
        before = replay.DEMO.read_bytes()
        shown = self.rookie("record-demo", "--provider", "standin")
        self.assertEqual(replay.DEMO.read_bytes(), before)
        self.assertIn(str(config.state_dir() / "demo.jsonl"), shown.replace("\n", ""))

    def test_a_file_that_is_no_recording_is_named(self):
        for name, content in (("empty", b""), ("text", b"hello"), ("list", b"[1]\n"), ("other", b'{"a": 1}\n'),
                              ("noise", bytes(range(256)))):
            path = self.folder() / name
            path.write_bytes(content)
            with self.subTest(name):
                self.assertRegex(self.rookie("replay", str(path)), r"is\s+neither\s+a\s+recording\s+nor")
        self.assertIn("There is no recording at", self.rookie("replay", str(self.folder())))

    def test_the_tour_is_not_saved_over_something(self):
        path = self.folder() / "notes.txt"
        path.write_text("mine", encoding="utf-8")
        self.assertRegex(self.rookie("tour", "--save", str(path)), r"is\s+a\s+file")
        self.assertRegex(self.rookie("tour", "--save", str(path.parent)), r"is\s+not\s+empty")
        self.assertEqual(path.read_text(encoding="utf-8"), "mine")


class Trainer(Terminal):
    """You are the customer first, and the trainer after that."""

    def test_a_first_day_typed_in_the_terminal(self):
        shown = self.rookie("train", "--typed", "--provider", "standin", typed=[
            "1", "2", "1", "y",                                             # three questions, and a permission
            "8", "There's an extra charge on my bill.", "6318", "y", "", "Bye!", "y",
            ""])
        self.assertEqual([f"Question {n} of 3" in shown for n in (1, 2, 3)], [True] * 3)
        self.assertIn("Trainer  1\n", shown)
        self.assertIn("You are Tamar Katz, and your ID ends in 6318.", shown)
        self.assertIn("You      There's an extra charge on my bill.", shown)
        self.assertIn("? May I cancel the late fee on the December bill? [y/N] y", shown)
        self.assertRegex(shown, r"Account +late fee cancelled")
        self.assertRegex(shown, r"Filed as +a late fee")
        self.assertEqual(shown.count("Who is calling?"), 2)                # it asks again, until you stop

    def test_a_rookie_you_taught_is_still_there_tomorrow(self):
        copy = config.state_dir() / "train"

        def train(*typed):
            with mock.patch.dict(os.environ):           # the command moves there for good
                return self.rookie("train", "--typed", "--provider", "standin", typed=typed)

        def rules(folder):
            return (folder / "skills" / "late-fees.md").read_text(encoding="utf-8")
        train("1", "2", "1", "y", "")
        taught = rules(copy)
        shown = train("y", "")
        self.assertIn("Rookie still knows what you taught it", shown)
        self.assertNotIn("Question 1 of 3", shown)
        self.assertEqual(rules(copy), taught)
        train("n", "2", "2", "2", "n", "")              # or a new one, and the old one moves aside
        self.assertNotEqual(rules(copy), taught)
        [aside] = config.state_dir().glob("train-*")
        self.assertEqual(rules(aside), taught)

    def test_after_a_break_only_the_open_questions_are_asked(self):
        with mock.patch.object(terminal, "typed_answer", lambda model: lambda number, *_: seen.append(number)
                               or ("calls", "", "yes")):
            seen, root = [], self.root
            shadow.study(StandInModel(), root / "skills")
            ask.save([ask.record(ask.pick(shadow.load())[0], "calls", "", "yes")])
            with self.typing("n", ""):
                terminal.train(config.load("standin"), StandInModel(), root, taught=True)
        self.assertEqual((seen, len(ask.load())), ([2, 3], 3))

    def test_new_customers_can_call_too(self):
        with newcomers(self.folder()):
            shown = self.rookie("train", "--typed", "--provider", "standin", typed=[
                "1", "2", "1", "n",
                "1", "What is this charge?", "3815", "Bye!", "y",
                "2", "What do I have to pay?", customer("050-000-0002")["id_last4"], "Bye!", "y",
                ""])
        self.assertRegex(shown, r"Avi Cohen +last bill ₪144\n")
        self.assertRegex(shown, r"Michal Levi +no bill yet\n")
        self.assertIn("Your bill is ₪144; the reason is a ₪25 late fee.", shown)
        self.assertIn("There is no bill yet, because you are new.", shown)

    def test_a_mistake_is_repaired_on_the_private_copy(self):
        copy = self.folder()
        skills.copy_folder(config.DAY_ONE_DIR, copy / "skills")
        model, settings = StandInModel(), config.load("standin")
        ledger = gate.Ledger(gate.Policy(), model.model)
        for skill in ledger.data:
            ledger.set(skill, "ask_first")
        with self.typing("Why did I pay more this month?", "5561", "Thanks, bye.",
                         "n", "5", "3", "n", "They would like to know in time",   # what should have happened
                         "y", "n", "Tell them what the alert does", "y"):         # repair it, not like that, yes
            terminal.phone_call(settings, model, customer("050-000-0003"), copy / "skills", root=copy)
            terminal.repair_here(settings, model, copy)
        for part in ("It did not turn on the usage alert", "Attempt 1", "skills/data-usage.md", "practice calls",
                     "Attempt 2", "Tell them what the alert does", "Approved. Make the same call again and see."):
            self.assertIn(part, self.shown)
        self.assertIn("Tell them what the alert does", (copy / "skills" / "data-usage.md").read_text(encoding="utf-8"))
        self.assertNotIn("missing usage_alert", self.shown)


    def test_the_colleague_who_takes_care_of_it_hears_about_it(self):
        model, settings = StandInModel(), config.load("standin")
        for level, left in (("suggest", True), ("alone", False)):
            gate.Ledger(gate.Policy(), model.model).set("late-fees", level)
            with self.subTest(level=level), self.typing("There's an extra charge on my bill.", "3815", "Bye."):
                terminal.phone_call(settings, model, customer("050-000-0001"), config.SKILLS_DIR, review_after=False)
            self.assertEqual("Left for you  cancel the late fee on the December bill" in self.shown, left, self.shown)


class FromTheCommandLine(RepoTest):
    """The commands as a person types them, in a copy of the repo."""

    def test_test_calls_a_repair_and_the_trainers_answer(self):
        home = self.folder() / "rookie"
        program(home)
        shutil.copytree(config.DAY_ONE_DIR, home / "skills")
        shutil.copy(config.ROOT / ".gitignore", home)
        (home / "tests" / "regressions").mkdir(parents=True)
        (home / "tests" / "regressions" / ".gitkeep").touch()
        git(home.parent, "init", "-q", "-b", "main", str(home))
        git(home, "add", "-A")
        git(home, "commit", "-q", "-m", "day one")

        def rookie(*argv, ends=0):
            done = subprocess.run([sys.executable, "-m", "rookie", *argv], cwd=home, capture_output=True, text=True,
                                  encoding="utf-8", timeout=120, env={**os.environ, "ROOKIE_PROVIDER": "standin"})
            self.assertEqual(done.returncode, ends, done.stdout + done.stderr)
            self.assertNotIn("Traceback", done.stderr)
            return done.stdout + done.stderr
        self.assertIn("ask first   you decided this", rookie("levels", "set", "all", "ask_first"))
        self.assertIn("went right", rookie("drill"))
        proposal = rookie("fix")
        self.assertRegex(proposal, r"What went wrong\n  Mistake R001")
        self.assertRegex(proposal, r"the failed call +no +yes")
        self.assertIn(f"{config.COMMAND} approve", proposal)
        self.assertIn("still waiting for your answer", rookie("fix", ends=1))
        self.assertIn("Rejected R001", rookie("reject", "--why", "Say it more kindly"))
        rookie("fix")
        self.assertIn("Approved", rookie("approve"))
        self.assertIn("mistake R", "".join(path.read_text(encoding="utf-8") for path in (home / "skills").glob("*.md")))
        self.assertEqual(git(home, "status", "--porcelain").strip(), "")
        rule = "- A rule that is not in git yet. [trainer]\n"
        with (home / "skills" / "credits.md").open("a", encoding="utf-8") as file:
            file.write(rule)
        self.assertIn("Rookie's first morning again", rookie("reset"))
        self.assertNotIn(rule, (home / "skills" / "credits.md").read_text(encoding="utf-8"))
        self.assertIn(rule, (shadow.before() / "credits.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
