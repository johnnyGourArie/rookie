import unittest

from rookie import config, gate, models, skills
from rookie.loop import HANDOVER, Call, system_prompt
from rookie.models import Reply
from rookie.standin import StandInModel
from rookie.tools import Account
from rookie.trace import Trace

from .helpers import Script, customer, use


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

    def test_a_hebrew_call_uses_the_companys_own_names(self):
        for opening, named in (("למה החשבון שלי עלה?", True), ("Why did my bill go up?", False)):
            with self.subTest(opening):
                model = Script(use(("get_bills", {})), use(("open_skill", {"name": "late-fees"})))
                call, account = call_with(model)
                account.verified = True
                call.hear(opening)
                self.assertEqual(["קנס איחור בתשלום" in result.content for result in model.results], [named, named])
                call.hear("3815")
                notes = ["תעודת זהות" in text for text in model.said if opening in text or text == "3815"]
                self.assertEqual(notes, [named, False])         # once, with the first line

    def test_only_digits_the_caller_said_are_checked(self):
        for heard, counts in (("Why is my bill higher?", False), ("It's 38 15.", True), ("381, one, five", False),
                              ("three eight one five", True), ("שלוש שמונה אחת חמש", True)):
            with self.subTest(heard):
                model = Script(use(("verify_identity", {"id_last4": "3815"})))
                call, account = call_with(model)
                call.hear(heard)
                self.assertEqual((account.verified, "has not said" in model.results[0].content), (counts, not counts))

    def test_every_call_starts_with_the_same_instructions(self):
        prompt = system_prompt(skills.load_all(config.DAY_ONE_DIR))
        for private in ("050-", customer()["name"], customer()["id_last4"]):
            self.assertNotIn(private, prompt)

    def test_nobody_hears_an_answer_made_up_without_a_skill(self):
        def talk(*steps):
            model = Script(use(("verify_identity", {"id_last4": "3815"})), *steps)
            call, _ = call_with(model)
            return call.hear("It's 3815. Why is my bill higher?"), [e["kind"] for e in call.trace.events]

        guess, checked = Reply("I guess it is tax.", model="stand-in"), Reply("A late fee.", model="stand-in")
        heard, kinds = talk(guess, use(("open_skill", {"name": "late-fees"})), checked)
        self.assertEqual((heard, kinds.count("held_back")), ("A late fee.", 1))
        self.assertEqual(talk(use(("open_skill", {"name": "billing"})), checked)[1].count("held_back"), 0)
        heard, kinds = talk(use(("open_skill", {"name": "identity"})), guess, guess)     # asked once, not for ever
        self.assertEqual((heard, kinds.count("held_back")), (guess.text, 1))
        looks = use(("get_bills", {}))
        self.assertEqual(talk(looks, use(("open_skill", {"name": "late-fees"})), looks, checked)[1].count("reminded"), 1)
        self.assertEqual(talk(use(("open_skill", {"name": "billing"})), looks, checked)[1].count("reminded"), 0)

    def test_the_reason_is_logged_when_the_caller_just_hangs_up(self):
        hello, wrong = Reply("Hello.", model="stand-in"), use(("log_call_reason", {"reason": "billing"}))
        right = use(("log_call_reason", {"reason": "late_fee"}), ("waive_late_fee", {"bill_id": "2026-12"}))
        call, account = call_with(Script(hello, wrong, right))
        call.account.verified = True
        call.hear("What is this fee?")
        call.wrap_up()
        self.assertEqual((account.reason, account.actions, call.over), ("late_fee", [], True))
        for done in ({"reason": "roaming"}, {"handed_over": True}):         # nothing left to ask
            call, account = call_with(Script(hello))
            call.hear("Hello?")
            vars(account).update(done)
            call.wrap_up()
            self.assertNotIn("hung_up", [e["kind"] for e in call.trace.events])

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
