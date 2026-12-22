"""Test calls when the service fails or the money runs out."""
import unittest
from unittest import mock

from rookie import config, drill, models, trace
from rookie.models import ModelError, Reply, Usage
from rookie.scenarios import suite
from rookie.standin import StandInModel

from .helpers import Script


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
