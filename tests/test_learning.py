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
        self.assertEqual(judged(relation="contradicts_handbook", line="H-3.2")[0], "ask")   # only a person overrules it
        self.assertEqual(judged(relation="contradicts_handbook")[0], "copy")                # it names no line
        self.assertEqual(judged(cheaper=True)[0], "ask")                                    # not its money to spend

    def test_it_looks_again_at_what_nothing_explains(self):
        by_skill = {f["skill"]: f for f in FINDINGS}

        class Forgetful(StandInModel):
            asked = []

            def structured(self, system, prompt, schema, effort="high"):
                if "same" in schema["properties"]:
                    return {"line_asks": "", "same": "Data above" not in prompt}, None
                if "true" in schema["properties"]:
                    return super().structured(system, prompt, schema, effort)
                self.asked.append((prompt, schema))
                if len(self.asked) == 1:            # one habit missing, and one taken for a handbook rule
                    known = dict(by_skill["payments"], relation="matches_handbook")
                    others = [f for f in FINDINGS if f["skill"] not in ("data-usage", "payments")]
                    return {"findings": [*others, known]}, None
                if "usage alert" in prompt.split("missed something")[1]:    # that line is only about the same subject
                    return dict(by_skill["data-usage"], relation="matches_handbook", handbook_rule="H-6.1"), None
                return dict(by_skill["payments"]), None

        told = []
        findings, _ = shadow.learn(Forgetful(), told.append)
        self.assertEqual([line.split(": ")[1] for line in told], ["usage alert on (8 calls)", "payment plan (9 calls)"])
        (first, _), (second, form), _ = Forgetful.asked
        self.assertTrue(second.startswith(first))           # so a service charges little for the second reading
        self.assertIn("in 8 calls: usage alert on\nC01 · rep Dana", second[len(first):])
        self.assertEqual(form["properties"]["calls"]["items"]["enum"],
                         ["C01", "C09", "C15", "C22", "C30", "C48", "C51", "C56"])      # it cannot wander off
        self.assertEqual(sorted(f["skill"] for f in findings), sorted(f["skill"] for f in FINDINGS))

    def test_a_habit_in_other_words_is_one_habit(self):
        class Wordy(StandInModel):
            def structured(self, system, prompt, schema, effort="high"):
                if "findings" not in schema["properties"]:
                    return super().structured(system, prompt, schema, effort)
                late_fee = next(f for f in FINDINGS if f["skill"] == "late-fees")
                again = dict(late_fee, habit="Cancel it for loyal customers.", calls=late_fee["calls"][:3])
                worse = dict(again, danger="pays_because_caller_is_angry")
                return {"findings": FINDINGS + [again, worse]}, None

        findings = shadow.learn(Wordy())[0]
        self.assertEqual(len(findings), len(FINDINGS) + 1)
        self.assertEqual([f["verdict"] for f in findings if f["skill"] == "late-fees"], ["ask", "dont_copy"])

    def test_a_person_decides_when_the_model_doubts_a_danger(self):
        class Jumpy(StandInModel):
            asked = []

            def structured(self, system, prompt, schema, effort="high"):
                if "true" in schema["properties"]:
                    self.asked.append(prompt)
                    return {"who_and_why": "", "true": "usage alert" not in prompt}, None
                return {"findings": [dict(f, danger="skips_a_safety_check") if f["skill"] == "data-usage" else f
                                     for f in FINDINGS]}, None

        findings = shadow.learn(Jumpy())[0]
        verdicts = {f["skill"]: f["verdict"] for f in findings}
        self.assertEqual(verdicts, {"data-usage": "ask", "offers": "ask", "late-fees": "ask", "payments": "ask",
                                    "identity": "dont_copy", "credits": "dont_copy"})
        self.assertEqual(len(Jumpy.asked), 3)               # nothing is asked about a habit without a danger
        self.assertIn("because the caller is angry", " ".join(Jumpy.asked))
        self.assertNotIn("data-usage", [f["skill"] for f in ask.pick(findings)])        # the surer ones come first
        doubtful = next(f for f in findings if f["skill"] == "data-usage")
        self.assertEqual(ask.pick([doubtful]), [doubtful])
        self.assertNotIn("money", ask.question(doubtful))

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
