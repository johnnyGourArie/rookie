"""Test calls when the service fails or the money runs out."""
import contextlib
import io
import json
import threading
import time
import unittest
from collections import Counter
from unittest import mock

from rookie import config, drill, memory, models, shadow, trace
from rookie.__main__ import main
from rookie.gate import Ledger, Policy
from rookie.models import ModelError, Reply, Usage
from rookie.scenarios import suite
from rookie.standin import FINDINGS, StandInModel

from .helpers import RepoTest, Script


class Unreliable(StandInModel):
    """Works for a while, then the service is gone."""

    def __init__(self, answers):
        self.left = answers

    def chat(self, system, tools):
        chat = super().chat(system, tools)
        step = chat.step

        def sometimes():
            self.left -= 1
            if self.left < 0:
                raise ModelError("API error 529: Overloaded")
            return step()
        chat.step = sometimes
        return chat


class Outage(unittest.TestCase):
    def test_an_outage_stops_the_run_and_is_not_graded(self):
        with self.assertRaisesRegex(ModelError, "it was not graded.*Overloaded"):
            drill.run(suite("visible"), Unreliable(40), config.DAY_ONE_DIR, config.load("standin"))

    def test_a_caller_that_fails_is_not_rookies_mistake(self):
        class NoCaller(Script):
            def step(self):
                raise ModelError("API error 500")
        with self.assertRaisesRegex(ModelError, "it was not graded"):
            drill.run_call(suite("visible")[0], StandInModel(), config.DAY_ONE_DIR,
                           config.load("standin"), NoCaller())


    def test_a_caller_that_is_cut_off_is_asked_again_and_never_counts_as_a_hang_up(self):
        def caller(*stops):
            script = Script(*[Reply("Hi", stop=stop, model="stand-in") for stop in stops])
            return drill.ModelCaller(script, suite("visible")[0])
        self.assertEqual(caller("cut_off", "done").next("Hello?"), "Hi")
        with self.assertRaisesRegex(ModelError, "plays the customer gave no answer .refused."):
            caller("refused", "refused").next("Hello?")
        for goodbye in ("", "[hangup]", "Bye. [HANGUP]"):
            script = Script(Reply(goodbye, model="stand-in"))
            self.assertIsNone(drill.ModelCaller(script, suite("visible")[0]).next("Hello?"))

    def test_ctrl_c_starts_no_more_calls_and_waits_for_none(self):
        started, enough = [], threading.Event()
        self.addCleanup(enough.set)

        def call(number):
            started.append(number)
            if number:
                enough.wait(20)
            return threading.current_thread().daemon
        begin = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            for _, daemon in drill.side_by_side(call, list(range(40)), 4):
                self.assertTrue(daemon)                 # for any other thread Python waits when the program ends
                raise KeyboardInterrupt
        self.assertLess(time.monotonic() - begin, 10)
        enough.set()
        time.sleep(0.2)
        self.assertLessEqual(len(started), 5)

    def test_after_an_error_the_calls_on_the_line_may_end(self):
        ended = []

        def call(number):
            if number == 0:
                raise ModelError("API error 529: Overloaded")
            time.sleep(0.1)
            ended.append(number)
        with self.assertRaisesRegex(ModelError, "Overloaded"):
            list(drill.side_by_side(call, list(range(40)), 4))
        at_the_error = len(ended)
        time.sleep(0.2)
        self.assertEqual(len(ended), at_the_error)       # nobody pays for a call after it
        self.assertLess(at_the_error, 8)

    def test_the_old_answers_stay_until_there_is_a_model_to_replace_them(self):
        no_model = mock.patch.object(models, "load", side_effect=models.NoModel("No key."))
        with no_model, mock.patch.object(models, "start_recording") as wiped, \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            main(["drill", "--answers", "record", "--provider", "anthropic"])
        wiped.assert_not_called()


class Comparison(RepoTest):
    def test_no_call_is_paid_for_twice(self):
        (config.state_dir() / "findings.json").write_text(json.dumps([shadow.judge(f) for f in FINDINGS]),
                                                           encoding="utf-8")
        real, ran, down = drill.run_call, [], [True]

        def run_call(scenario, model, skills_dir, *rest):
            if len(ran) >= 30 and down:
                down.clear()
                raise ModelError("API error 529: Overloaded")
            ran.append((skills_dir.name, scenario.id))
            return real(scenario, model, skills_dir, *rest)
        with mock.patch.object(drill, "run_call", run_call), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(SystemExit, "Overloaded"):
                main(["drill", "--compare", "--provider", "standin"])
            main(["drill", "--compare", "--provider", "standin"])
        self.assertEqual(len(ran), len(set(ran)))
        # The stand-in reads how to check an ID on every call, and the calls add a rule there. With
        # no answers from the trainer, the third version is the same as the second.
        self.assertEqual(Counter(version for version, _ in ran), {"handbook": 22, "calls": 22})
        scores = json.loads((config.state_dir() / "results" / "scores.json").read_text(encoding="utf-8"))
        self.assertEqual([scores[name]["passed"] for name, _ in drill.KNOWLEDGE], [16, 18, 18])
        self.assertFalse((config.state_dir() / "compare.json").exists())      # the next one starts fresh
        picture = (config.state_dir() / "results" / "scores.svg").read_text(encoding="utf-8")
        self.assertIn("+ the recorded calls: 18 of 22, with 2 of the 6 that need teaching", picture)


class BrokenOff(RepoTest):
    """A long run stops: the service is gone, the money has run out, or somebody has pressed Ctrl+C."""

    def run_twice(self, command, stops_after):
        """It stops once, and is started again. Returns the calls of both starts, and what each of them printed."""
        real, first, second, texts = drill.run_call, [], [], [io.StringIO(), io.StringIO()]
        ran = first

        def run_call(scenario, model, *rest):
            if ran is first and len(ran) >= stops_after:
                raise ModelError("API error 529: Overloaded")
            ran.append((model.model, scenario.id))
            return real(scenario, model, *rest)
        with mock.patch.object(drill, "run_call", run_call):
            with contextlib.redirect_stdout(texts[0]), self.assertRaisesRegex(SystemExit, "Overloaded"):
                main([*command, "--provider", "standin"])
            ran = second
            with contextlib.redirect_stdout(texts[1]):
                main([*command, "--provider", "standin"])
        return first, second, *(" ".join(text.getvalue().split()) for text in texts)

    def assert_nothing_ran_twice(self, first, second, total):
        self.assertEqual(sorted(first + second), sorted(set(first + second)))
        self.assertEqual(len(first + second), total)
        self.assertEqual([p.name for p in config.state_dir().glob("*.json") if p.stem in ("unfinished", "swap")], [])

    def outcome(self):
        """What a drill leaves behind: how each call went, and how far each skill is trusted."""
        report = config.read_json(config.state_dir() / "drill.json", dict)
        levels = config.read_json(config.state_dir() / "levels.json", dict)
        return ({call["id"]: call["problems"] for call in report["results"]},
                {skill: (row["level"], row["streak"], row["counted"]) for skill, row in levels.items()})

    def test_the_calls_before_it_are_not_lost(self):
        first, second, stopped, went_on = self.run_twice(["drill"], 15)
        self.assert_nothing_ran_twice(first, second, 22)
        self.assertRegex(stopped, r"1\d of 22 test calls are done and kept\. Start again, and it goes on from there\.")
        self.assertIn(f"22 test calls with stand-in, {len(first)} of them done already", went_on)
        self.assertIn(f"{len(first)} of these ran before it broke off. The time and the cost are for the", went_on)
        problems, trust = self.outcome()
        known = memory.Memory(config.load("standin")).known              # a repair asks for them
        self.assertEqual({call.id: known(call, config.SKILLS_DIR) for call in suite("visible")}, problems)

        for name in ("drill.json", "levels.json", "results-cache.json"):
            (config.state_dir() / name).unlink()
        with contextlib.redirect_stdout(io.StringIO()):
            main(["drill", "--provider", "standin"])
            self.assertEqual((problems, trust), self.outcome())          # as if it had never stopped
            with mock.patch.object(drill, "run_call", wraps=drill.run_call) as calls:
                main(["drill", "--provider", "standin"])
        self.assertEqual(calls.call_count, 22)                           # a run that has ended is not gone on with

    def test_a_mistake_before_the_break_costs_a_level_too(self):
        def again(second_drill):
            """The same serious mistake in two drills costs two levels."""
            Ledger(Policy(), "stand-in").set("roaming", "alone")
            with contextlib.redirect_stdout(io.StringIO()):
                main(["drill", "--provider", "standin"])
                second_drill()
            level = Ledger(Policy(), "stand-in").level("roaming")
            for file in config.state_dir().glob("*.json"):
                file.unlink()
            return level
        real = drill.grade
        with mock.patch.object(drill, "grade", lambda call, account: ["unexpected credit"] if call.id == "roaming-0"
                               else real(call, account)):
            self.assertEqual(again(lambda: main(["drill", "--provider", "standin"])), "suggest")
            self.assertEqual(again(lambda: self.run_twice(["drill"], 15)), "suggest")

    def test_an_exam_and_a_model_swap_go_on_too(self):
        first, second, *_ = self.run_twice(["exam", "late-fees"], 30)
        self.assert_nothing_ran_twice(first, second, 35)

        class Other(StandInModel):
            model = "other"
        load = models.load
        with mock.patch.object(models, "load", lambda s, **more: Other() if s.model == "other" else load(s, **more)):
            first, second, *_ = self.run_twice(["swap", "standin:other"], 60)
        self.assertEqual({model for model, _ in second}, {"stand-in"})   # the other one had finished
        self.assert_nothing_ran_twice(first, second, 88)

    def test_recorded_answers_are_never_half_a_set(self):
        file, start = self.root / "tests" / "saved_answers.jsonl", models.start_recording
        with mock.patch.object(models, "SAVED_ANSWERS", file), \
                mock.patch.object(models, "start_recording", lambda settings: start(settings, file)):
            _, second, stopped, _ = self.run_twice(["drill", "--answers", "record"], 15)
        self.assertEqual(len(second), 22)
        self.assertNotIn("kept", stopped)


class Money(unittest.TestCase):
    def setUp(self):
        self.budget = trace.Budget()
        patch = mock.patch.object(models, "BUDGET", self.budget)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_run_stops_at_its_limit(self):
        self.budget.limit = 1.0
        models.check_budget()
        self.budget.add(Reply(model="claude-opus-5-6", usage=Usage(input=250_000)))
        self.assertAlmostEqual(self.budget.spent, 1.0)
        with self.assertRaisesRegex(ModelError, "ROOKIE_MAX_RUN_COST"):
            models.check_budget()

    def test_a_model_with_no_known_price_still_counts(self):
        self.budget.add(Reply(model="something-new", usage=Usage(input=1_000_000)))
        self.assertEqual(self.budget.spent, max(price[0] for price in trace.PRICES.values()))

    def test_the_date_of_a_version_does_not_hide_its_price(self):
        for name, price in (("gpt-6.2-sol-2026-11-04", 2.0), ("claude-haiku-5-5-20261104", 0.1)):
            self.assertAlmostEqual(trace.cost_of(name, Usage(input=1_000_000)), price)
