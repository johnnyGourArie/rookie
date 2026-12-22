"""The whole path from day one to the trainer's answers, with the scripted model.

These prove the plumbing (rules applied, grading, hidden calls), not that any
real model is clever.
"""
import tempfile
import unittest
from pathlib import Path

from rookie import ask, config, drill, shadow, skills
from rookie.scenarios import decisions, needs_teaching, suite
from rookie.standin import FINDINGS, StandInModel


def answer_from_key(number, total, finding, text):
    return decisions()[ask.habit_of(finding)], "", "from the answer key"


class Learning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = StandInModel()
        cls.settings = config.load("standin")
        cls.findings, cls.dropped = shadow.learn(cls.model)
        cls.answers = ask.interview(cls.findings, answer_from_key)

    def test_every_finding_points_at_real_calls(self):
        self.assertEqual(self.dropped, [])
        self.assertTrue(all(set(f["calls"]) <= shadow.call_ids() for f in self.findings))

    def test_the_model_reports_and_the_code_decides(self):
        def judged(danger="none", relation="not_in_handbook", line="", cheaper=False):
            done = shadow.judge({"danger": danger, "relation": relation, "handbook_rule": line,
                                 "customer_pays_less": cheaper, "habit": "Skip the check."})
            return done["verdict"], done["rule"]

        self.assertEqual(judged(), ("copy", "Skip the check."))
        self.assertEqual(judged("skips_a_safety_check"), ("dont_copy", "Never do this: Skip the check."))
        self.assertEqual(judged("pays_because_caller_is_angry", cheaper=True)[0], "dont_copy")
        self.assertEqual(judged(relation="contradicts_handbook", line="H-3.2")[0], "ask")    # only a person overrules it
        self.assertEqual(judged(relation="contradicts_handbook")[0], "copy")                 # it names no line
        self.assertEqual(judged(cheaper=True)[0], "ask")                                     # not its money to spend

    def test_it_looks_again_at_what_nothing_explains(self):
        class Forgetful(StandInModel):
            asked = []

            def structured(self, system, prompt, schema, effort="high"):
                self.asked.append(prompt)
                if len(self.asked) == 1:
                    return {"findings": [f for f in FINDINGS if f["skill"] != "data-usage"]}, None
                return {"findings": FINDINGS}, None         # it repeats what it said before

        told = []
        findings, _ = shadow.learn(Forgetful(), told.append)
        self.assertIn("usage alert on (7 calls)", told[0])
        first, second = Forgetful.asked
        self.assertTrue(second.startswith(first))           # so a service charges little for the second reading
        question = second[len(first):]
        self.assertIn("usage alert on:\n  C01 · rep Dana", question)
        self.assertNotIn("late fee", question.split("the system recorded:")[1])      # found the first time
        self.assertEqual(sorted(f["skill"] for f in findings), sorted(f["skill"] for f in FINDINGS))

    def test_an_answer_replaces_only_the_line_it_breaks(self):
        finding = shadow.judge({"title": "Offer 10% off", "skill": "offers", "calls": ["C04"], "danger": "none",
                                "habit": "Offer 10% off.", "handbook_rule": "H-7.1", "customer_pays_less": True,
                                "relation": "not_in_handbook"})
        with tempfile.TemporaryDirectory() as folder:
            skills.copy_folder(config.DAY_ONE_DIR, folder)
            before = [r.text for r in skills.load_all(folder)["offers"].rules]
            ask.apply([ask.record(finding, "calls", "", "Yes.")], folder)
            self.assertEqual([r.text for r in skills.load_all(folder)["offers"].rules], [*before, "Offer 10% off."])

    def test_the_question_quotes_the_handbook(self):
        late_fee = next(f for f in self.findings if f["skill"] == "late-fees")
        self.assertEqual(ask.question(late_fee), "The handbook says: Late fees are never cancelled. But in the calls, "
                         "representatives do this: Cancel the late fee for customers of 5 or more years, at most once "
                         "every 12 months. Which one do I follow?")
        offer = next(f for f in self.findings if f["skill"] == "offers")
        self.assertTrue(ask.question(offer).startswith("In the calls, representatives do something the handbook "
                                                       "doesn't ask for, and it costs money: When a first-year"))

    def test_answer_key_score(self):
        result = shadow.score(self.findings)
        self.assertGreaterEqual(result["found"], 5)
        self.assertEqual(result["copied_bad_habits"], 0)

    def test_three_questions_none_about_a_bad_habit(self):
        self.assertEqual(len(self.answers), 3)
        self.assertTrue(all(a["finding"]["verdict"] == "ask" for a in self.answers))
        self.assertEqual(self.answers[0]["habit"], "late_fee")     # a clash with the handbook first

    def test_each_step_of_knowledge_passes_more_hidden_calls(self):
        with tempfile.TemporaryDirectory() as folder:
            versions = drill.build_versions(Path(folder), self.findings, self.answers)
            reports = [drill.run(suite("hidden"), self.model, versions[name], self.settings)
                       for name, _ in drill.KNOWLEDGE]
        self.assertEqual([report.passed for report in reports], [16, 18, 22])
        taught = [sum(r.passed for r in report.results if needs_teaching(r.scenario)) for report in reports]
        self.assertEqual(taught, [0, 2, 6])             # the whole gain is what it was taught
