"""Test calls when the service fails or the money runs out."""
import contextlib
import io
import json
import unittest
from collections import Counter
from unittest import mock

from rookie import config, drill, models, shadow, trace
from rookie.__main__ import main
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
        with self.assertRaisesRegex(ModelError, "nothing was graded.*Overloaded"):
            drill.run(suite("visible"), Unreliable(40), config.DAY_ONE_DIR, config.load("standin"))

    def test_a_caller_that_fails_is_not_rookies_mistake(self):
        class NoCaller(Script):
            def step(self):
                raise ModelError("API error 500")
        with self.assertRaisesRegex(ModelError, "nothing was graded"):
            drill.run_call(suite("visible")[0], StandInModel(), config.DAY_ONE_DIR,
                           config.load("standin"), NoCaller())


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
