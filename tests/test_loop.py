import unittest

from rookie import config, gate, models
from rookie.loop import HANDOVER, Call
from rookie.models import Reply
from rookie.standin import StandInModel
from rookie.tools import Account
from rookie.trace import Trace

from .helpers import Script, customer


def call_with(model):
    account = Account(customer())
    policy = gate.Policy()
    call = Call(model, account, gate.Gate(policy, gate.Ledger(policy)), Trace(),
                config.DAY_ONE_DIR, config.load("standin"))
    return call, account


class OneCall(unittest.TestCase):
    def test_why_did_my_bill_go_up(self):
        call, account = call_with(StandInModel())
        call.hear("Why did my bill go up?")
        answer = call.hear("3815")
        self.assertIn("late fee", answer)
        self.assertEqual(account.reason, "late_fee")
        kinds = [e["kind"] for e in call.trace.events]
        for kind in ("caller", "skill", "tool", "result", "model", "rookie"):
            self.assertIn(kind, kinds)

    def test_a_refusal_ends_with_a_person(self):
        call, account = call_with(Script(Reply(stop="refused", model="stand-in")))
        self.assertIn(HANDOVER["en"], call.hear("hello"))
        self.assertTrue(account.handed_over and call.over)

    def test_it_gives_up_in_the_callers_language(self):
        call, _ = call_with(Script(Reply("בטח.", model="stand-in"), Reply(stop="refused", model="stand-in")))
        call.hear("למה החשבון שלי עלה?")
        self.assertEqual(call.hear("3815"), HANDOVER["he"])       # digits are not English

    def test_the_cost_limit_ends_the_call(self):
        call, account = call_with(StandInModel())
        call.trace.cost = 99.0
        self.assertIn(HANDOVER["en"], call.hear("hello"))


class SavedAnswers(unittest.TestCase):
    def test_replay_gives_the_recorded_answers_with_no_model(self):
        path = config.state_dir() / "answers-test.jsonl"
        path.unlink(missing_ok=True)
        first, account = call_with(models.SavedModel(path, StandInModel()))
        said = [first.hear("Why did my bill go up?"), first.hear("3815")]
        again, account2 = call_with(models.SavedModel(path))
        self.assertEqual([again.hear("Why did my bill go up?"), again.hear("3815")], said)
        self.assertEqual(account2.reason, account.reason)

    def test_replay_of_something_never_recorded_says_so(self):
        call, account = call_with(models.SavedModel(config.state_dir() / "nothing.jsonl"))
        call.hear("hello")
        errors = [e["error"] for e in call.trace.events if e["kind"] == "error"]
        self.assertIn("No saved answer", errors[0])
