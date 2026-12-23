"""What a person sees in the terminal: the welcome, the recorded day, a typed call and a repair."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from rookie import __main__ as command
from rookie import config, console, gate, models, replay, skills, terminal, words
from rookie.standin import StandInModel

from .helpers import RepoTest, customer, git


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
        for columns in (30, 50, 80, 200):
            with mock.patch.object(console.shutil, "get_terminal_size", return_value=os.terminal_size((columns, 24))):
                shown = console.message("Something is missing here. Get it with:  python3 -m pip install -r requirements.txt")
            self.assertIn("python3 -m pip install -r requirements.txt", [line.split("  ")[-1] for line in shown.splitlines()])

    def test_the_page_and_the_terminal_use_the_same_words(self):
        page = (config.ROOT / "rookie" / "screen" / "words.js").read_text(encoding="utf-8")

        def on_the_page(name):
            inside = re.search(rf"const {name} = \{{(.*?)\}};", page, re.S)[1]
            return dict(re.findall(r'(\w+): "([^"]*)"', inside))
        self.assertEqual(on_the_page("REASONS"), words.REASONS)
        self.assertEqual(on_the_page("KINDS"), words.KINDS)
        self.assertEqual(on_the_page("CHANGES"), {**words.CHANGES, "hand_over": "pass the call to a person"})


class RecordedDay(Terminal):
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


class FromTheCommandLine(RepoTest):
    """The commands as a person types them, in a copy of the repo."""

    def test_test_calls_a_repair_and_the_trainers_answer(self):
        home = self.folder() / "rookie"
        for name in ("rookie", "world"):
            shutil.copytree(config.ROOT / name, home / name, ignore=shutil.ignore_patterns("__pycache__"))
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
        self.assertIn("Rookie's first morning again", rookie("reset"))


if __name__ == "__main__":
    unittest.main()
