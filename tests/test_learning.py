"""The whole path from day one to the trainer's answers, with the scripted model.

These prove the plumbing (rules applied, grading, hidden calls), not that any
real model is clever.
"""
import tempfile
import unittest
from pathlib import Path

from rookie import ask, config, drill, shadow
from rookie.scenarios import decisions, suite
from rookie.standin import StandInModel


def answer_from_key(number, total, finding, text):
    return decisions()[ask.habit_of(finding)], "", "from the answer key"


class Learning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = StandInModel()
        cls.settings = config.load("standin")
        cls.findings, cls.dropped, _ = shadow.learn(cls.model)
        cls.answers = ask.interview(cls.findings, answer_from_key)

    def test_every_finding_points_at_real_calls(self):
        self.assertEqual(self.dropped, [])
        self.assertTrue(all(set(f["calls"]) <= shadow.call_ids() for f in self.findings))

    def test_two_things_no_model_decides(self):
        def settled(verdict, relation="contradicts_handbook", line="H-1.1", rule="Skip the ID check."):
            done = shadow.settle({"verdict": verdict, "relation": relation, "handbook_rule": line, "rule": rule})
            return done["verdict"], done["rule"]

        self.assertEqual(settled("dont_copy"), ("dont_copy", "Never do this: Skip the ID check."))
        self.assertEqual(settled("dont_copy", rule="Never skip it."), ("dont_copy", "Never skip it."))
        self.assertEqual(settled("copy")[0], "ask")                   # only a person overrules the handbook
        self.assertEqual(settled("copy", line="")[0], "copy")         # it names no line that would be broken
        self.assertEqual(settled("copy", "not_in_handbook")[0], "copy")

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
            passed = [drill.run(suite("hidden"), self.model, versions[name], self.settings).passed
                      for name, _ in drill.KNOWLEDGE]
        self.assertEqual(passed, [16, 18, 22])
