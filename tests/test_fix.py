"""Self-repair on a throwaway git repository, with the scripted model."""
import contextlib
import gc
import io
import json
import unittest
from collections import Counter
from unittest import mock

from rookie import ask, drill, fix, guard, models, pulls, shadow, skills
from rookie.__main__ import main
from rookie.config import Trouble, state_dir, write_json
from rookie.scenarios import decisions, exam, regressions, suite
from rookie.standin import StandInModel
from rookie.words import KINDS

from .helpers import RepoTest, git, newcomers

LIVE_CALL = [{"kind": "call_start", "call": "x", "phone": "050-000-0001"},
             {"kind": "caller", "text": "What is this extra charge?"},
             {"kind": "caller", "text": "3815"},
             {"kind": "caller", "text": "Can you cancel it?"},
             {"kind": "caller", "text": "bye"},
             {"kind": "call_end", "actions": [], "reason": "late_fee", "handed_over": False,
              "violations": [], "at": 1000.0}]


class CancelsEverything(StandInModel):
    """Proposes a fix that passes the failed call and breaks others."""

    def structured(self, system, prompt, schema, effort="high"):
        data = {"skill": "late-fees", "remove_rules": ["Never cancel a late fee."],
                "add_rules": ["Cancel the late fee for anyone who has one."], "why": "Be kind."}
        return data, models.Reply(model=self.model)


class SelfRepair(RepoTest):
    def setUp(self):
        super().setUp()
        self.model = StandInModel()

    def failed_test_call(self):
        report = drill.run(suite("visible"), self.model, self.root / "skills", self.settings,
                           traces="fix-test")
        return fix.from_drill(report.to_dict(), state_dir() / "traces" / "fix-test", self.settings,
                              root=self.root)

    def test_one_repair_after_another_from_a_single_drill(self):
        report = drill.run(suite("visible"), self.model, self.root / "skills", self.settings,
                           traces="fix-test").to_dict()
        fixed = []
        with self.assertRaisesRegex(fix.FixError, "passes now"):
            while len(fixed) < 10:
                case = fix.from_drill(report, state_dir() / "traces" / "fix-test", self.settings,
                                      root=self.root)
                result = fix.repair(case, self.settings, self.model, None, root=self.root)
                self.assertTrue(result.ok, result.check and result.check.failure)
                self.assertTrue(result.check.reproduced)      # it really failed before this change
                pulls.approve(pulls.publish(result, root=self.root)["id"], root=self.root)
                fixed.append(case.origin.split()[-1].rsplit("-", 1)[0])
        self.assertEqual(fixed, ["late_fee_loyal", "extra_data", "promo_ended"])
        self.assertEqual([s.id for s in regressions(self.root / "tests" / "regressions")],
                         ["R001", "R002", "R003"])

    def test_a_repair_never_gets_a_hidden_call(self):
        with contextlib.redirect_stdout(io.StringIO()):
            main(["drill", "--split", "hidden", "--provider", "standin"])
        self.assertFalse((state_dir() / "drill.json").exists())

    def test_mistake_to_test_to_branch_to_approval(self):
        pulls.check_ready(self.root)
        case = self.failed_test_call()
        result = fix.repair(case, self.settings, self.model, None, root=self.root)
        self.assertTrue(result.ok, result.check and result.check.failure)
        before, after = result.check.before, result.check.after
        self.assertEqual((before["visible test calls"], after["visible test calls"]),
                         ((16, 22), (18, 22)))

        record = pulls.publish(result, root=self.root)
        self.assertNotIn("mistake", (self.root / "skills" / "late-fees.md").read_text())
        changed = git(self.root, "diff", "--name-only", "main", record["branch"]).split()
        self.assertEqual(sorted(changed), ["skills/late-fees.md", f"tests/regressions/{case.scenario.id}.json",
                                           "tests/saved_answers.jsonl"])
        self.assertEqual(guard.check("main", record["branch"], self.root), [])

        pulls.approve(record["id"], root=self.root)
        self.assertIn(f"[mistake {record['id']}]", (self.root / "skills" / "late-fees.md").read_text())
        # What CI does: every past mistake again, from the saved answers, with no model.
        replay = models.SavedModel(self.root / "tests" / "saved_answers.jsonl")
        report = drill.run(regressions(self.root / "tests" / "regressions"), replay,
                           self.root / "skills", self.settings, traces="fix-replay")
        self.assertEqual((report.passed, report.total), (1, 1))

        # Studying the calls again starts from the handbook, but the approved change stays.
        shadow.study(self.model, self.root / "skills")
        rules = (self.root / "skills" / "late-fees.md").read_text()
        self.assertIn(f"[mistake {record['id']}]", rules)
        self.assertNotIn("Never cancel", rules)

    def test_only_calls_that_opened_the_changed_skill_run_again(self):
        case, run_call, ran = self.failed_test_call(), drill.run_call, []

        def counted(scenario, model, skills_dir, *rest):
            ran.append((skills_dir == self.root / "skills", scenario.kind))
            return run_call(scenario, model, skills_dir, *rest)

        with mock.patch.object(drill, "run_call", counted):
            first = fix.repair(case, self.settings, self.model, None, root=self.root)
            # 44 calls and the failed one as things were, then the failed one and what reads late-fees.
            self.assertEqual(Counter(as_it_was for as_it_was, _ in ran), {True: 45, False: 9})
            self.assertEqual({kind for as_it_was, kind in ran if not as_it_was}, {"late_fee_loyal", "late_fee_new"})
            ran.clear()
            fix.repair(case, self.settings, self.model, None, root=self.root)
            self.assertEqual(Counter(as_it_was for as_it_was, _ in ran), {True: 1, False: 1})   # all known by now
        self.assertEqual((first.check.ran, sum(total for _, total in first.check.after.values())), (8, 44))
        self.assertIn("8 of the 44 test calls were run again", pulls.text(first))
        self.assertNotIn("second try", pulls.text(first))

    def test_a_second_try_is_told(self):
        case, run_call, stumbled = self.failed_test_call(), drill.run_call, []

        def stumbles(scenario, model, skills_dir, *rest):
            result = run_call(scenario, model, skills_dir, *rest)
            if skills_dir != self.root / "skills" and scenario.id == "late_fee_new-1" and not stumbled:
                stumbled.append(True)
                result.problems = ["unexpected waive_late_fee"]
            return result
        with mock.patch.object(drill, "run_call", stumbles):
            result = fix.repair(case, self.settings, self.model, None, root=self.root)
        self.assertTrue(result.ok)
        self.assertIn("1 of them went wrong at first and had a second try", pulls.text(result))

    def test_nothing_of_a_repair_stays_in_the_temp_folder(self):
        result = fix.repair(self.failed_test_call(), self.settings, self.model, None, root=self.root)
        work = result.work
        self.assertTrue((work / "skills").is_dir())
        del result
        gc.collect()
        self.assertFalse(work.exists())

    def test_the_same_change_is_not_tested_twice(self):
        steps = []
        fix.repair(self.failed_test_call(), self.settings, CancelsEverything(), None, root=self.root,
                   progress=lambda step, **data: steps.append((step, data)))
        self.assertEqual([step for step, _ in steps if step != "testing"],
                         ["thinking", "proposal", "verified", "rejected", *["thinking", "rejected"] * 2])
        self.assertEqual([data["attempt"] for step, data in steps if step == "rejected"], [1, 2, 3])
        self.assertIn("tried before", steps[-1][1]["why"])

    def test_a_fix_that_breaks_other_calls_is_refused(self):
        case = self.failed_test_call()
        result = fix.repair(case, self.settings, CancelsEverything(), None, root=self.root)
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 3)
        self.assertIn("broke late_fee_new", result.check.failure)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_a_change_the_trainer_turned_down_never_comes_back(self):
        case = self.failed_test_call()
        first = fix.repair(case, self.settings, self.model, None, root=self.root)
        case.tried.append(fix.not_this(case.failed_at, first.change(), "trainer", "Only once a year."))
        stubborn, prompts = StandInModel(), []

        def the_same_again(system, prompt, schema, effort="high"):
            prompts.append(prompt)
            return first.proposal, models.Reply(model="stand-in")
        with mock.patch.object(stubborn, "structured", the_same_again), mock.patch.object(
                fix, "revise", lambda model, tried: first.proposal):
            again = fix.repair(case, self.settings, stubborn, None, root=self.root)
        self.assertFalse(again.ok)
        self.assertIsNone(again.check)                 # refused before any test call was paid for
        self.assertIn(first.added[0].text, prompts[0])
        self.assertIn('said: "Only once a year."', prompts[0])
        self.assertIn("exactly this change was tried before", prompts[0])

    def test_after_a_no_the_lines_the_trainer_means_go_and_the_rest_stays(self):
        case = self.failed_test_call()
        first = fix.repair(case, self.settings, self.model, None, root=self.root)
        change = first.change()
        change["added"] = [*change["added"], "Say it twice."]
        case.tried.append(dict(change, by="trainer", why="Leave out the last line."))
        second = fix.repair(case, self.settings, self.model, None, root=self.root)
        self.assertEqual((second.ok, second.attempts, second.change()), (True, 2, first.change()))
        self.assertIn("1. The trainer said no: Leave out the last line.", pulls.text(second))
        self.assertEqual(second.proposal["why"], first.proposal["why"])
        self.assertEqual(second.proposal["heard"], "The trainer said so.")
        case.tried.append(dict(second.change(), by="trainer", why="Only once a year."))
        third = fix.repair(case, self.settings, self.model, None, root=self.root)
        self.assertEqual(third.change()["added"], [*first.change()["added"], "Only once a year."])

    def test_a_rule_that_is_taken_out_and_put_back_keeps_its_source(self):
        skills_dir = self.root / "skills"
        rule = skills.load_all(skills_dir)["late-fees"].rules[0]
        other = "Say the date."
        proposal = {"skill": "late-fees", "why": "", "remove_rules": [rule.text],
                    "add_rules": [rule.text.lower(), other]}
        removed, added = fix.apply_change(proposal, skills_dir, "mistake R001")
        self.assertEqual((removed, [r.text for r in added]), ([], [other]))
        self.assertIn(rule, skills.load_all(skills_dir)["late-fees"].rules)
        with self.assertRaisesRegex(fix.FixError, "changes nothing"):
            fix.apply_change(proposal, skills_dir, "mistake R001")

    def test_what_was_tried_is_known_the_next_day(self):
        fix.report_mistake(LIVE_CALL, ["waive_late_fee"], "late_fee", False, "", "stand-in", self.root)
        for expected in (3, 6):
            case = fix.saved_mistake(self.root)
            result = fix.repair(case, self.settings, CancelsEverything(), None, root=self.root)
            self.assertEqual((result.ok, result.attempts), (False, expected))
        self.assertEqual([tried["by"] for tried in fix.saved_mistake(self.root).tried], ["tests", *["guard"] * 5])
        result = fix.repair(fix.saved_mistake(self.root), self.settings, self.model, None, root=self.root)
        self.assertIn("1. The tests said no: broke late_fee_new", pulls.text(result))

    def test_uncommitted_skills_are_refused(self):
        (self.root / "skills" / "credits.md").write_text("changed", encoding="utf-8")
        with self.assertRaises(fix.FixError):
            pulls.check_ready(self.root)

    def test_identity_rules_cannot_be_removed(self):
        proposal = {"skill": "identity", "add_rules": [], "why": "",
                    "remove_rules": ["If verification fails, share nothing and hand the call to a person."]}
        with self.assertRaises(fix.FixError):
            fix.apply_change(proposal, self.root / "skills", "mistake R001")

    def test_guard_stops_changes_to_tests_code_and_skill_names(self):
        test = self.root / "tests" / "regressions" / "R001.json"
        test.write_text(json.dumps({"expected": "strict"}))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "an old test")
        git(self.root, "checkout", "-q", "-b", "rookie/cheat")
        test.write_text(json.dumps({"expected": "anything"}))
        (self.root / "grading.py").write_text("passed = True\n")
        skill = self.root / "skills" / "credits.md"
        skill.write_text(skill.read_text().replace("name: credits", "name: money") + "Free text\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "cheat")
        found = "\n".join(guard.check("main", "rookie/cheat", self.root))
        for expected in ("existing test", "may not change", "name or description", "names its source"):
            self.assertIn(expected, found)

    def test_a_live_call_becomes_a_test_of_what_the_trainer_expected(self):
        case = fix.from_call(LIVE_CALL, ["waive_late_fee"], "late_fee", False, "Five years or more.",
                             root=self.root)
        self.assertEqual(case.problems, ["missing waive_late_fee"])
        self.assertEqual(case.scenario.expected, [["waive_late_fee", "2026-12"]])
        self.assertEqual((case.scenario.opening, case.scenario.lines),
                         ("What is this extra charge?", ["Can you cancel it?"]))


    def test_a_call_from_somebody_without_a_bill_can_be_reported_too(self):
        call = [dict(LIVE_CALL[0], phone="050-000-0002"), *LIVE_CALL[1:]]
        with newcomers(self.folder()):
            case = fix.from_call(call, [], None, True, "A new customer should get a person.", root=self.root)
        self.assertEqual((case.scenario.record["bills"], case.problems), ([], ["missing hand_over"]))


class Blocked(unittest.TestCase):
    def test_a_blocked_action_is_a_permission_matter_not_a_skill_mistake(self):
        events = [{"kind": "call_start", "call": "x", "phone": "050-000-0001"},
                  {"kind": "caller", "text": "Please cancel the fee."},
                  {"kind": "gate", "action": "waive_late_fee", "skill": "late-fees",
                   "level": "watch", "allowed": False},
                  {"kind": "call_end", "actions": [], "reason": "late_fee", "handed_over": False,
                   "violations": [], "at": 1000.0}]
        case, lowered, blocked = fix.report_mistake(events, ["waive_late_fee"], "late_fee", False,
                                                    "", "stand-in")
        self.assertEqual((case.problems, lowered, blocked), ([], [], ["waive_late_fee"]))


class ChangedMind(RepoTest):
    """The trainer answers "follow the handbook", and later wants on a call what that rules out. The test calls have
    to follow, or no repair could ever pass them."""

    def setUp(self):
        super().setUp()
        self.model = StandInModel()

    def answer(self, skill, decision, rule=""):
        finding = next(f for f in shadow.learn(self.model)[0] if f["skill"] == skill)
        answer = ask.record(finding, decision, rule, "")
        ask.apply([answer], self.root / "skills")
        ask.save([answer])

    def wants(self, change, phone="050-000-0001"):
        start, *rest = LIVE_CALL
        case, _, _ = fix.report_mistake([dict(start, phone=phone), *rest], [change], "late_fee", False, "",
                                        "stand-in", self.root)
        return case.changed_mind

    def test_what_a_trainer_says_last_counts(self):
        self.answer("late-fees", "handbook")
        self.assertEqual(decisions()["late_fee"], "handbook")
        self.assertTrue(self.wants("waive_late_fee"))
        self.assertEqual((decisions()["late_fee"], ask.load()[0]["decision"]), ("calls", "calls"))
        result = fix.repair(fix.saved_mistake(self.root), self.settings, self.model, None, root=self.root)
        self.assertTrue(result.ok, result.check and result.check.failure)
        self.assertIn("What they say last counts", pulls.text(result))
        rules = [rule.text for rule in skills.load_all(result.work / "skills")["late-fees"].rules]
        self.assertFalse([rule for rule in rules if rule.startswith("Never cancel")])

    def test_also_without_an_earlier_answer_and_a_later_answer_counts_again(self):
        self.assertEqual((self.wants("payment_plan"), decisions()["small_plan"]), (False, "calls"))
        self.answer("payments", "handbook")
        self.assertEqual(decisions()["small_plan"], "handbook")

    def test_a_rule_of_their_own_stays_as_it_is(self):
        self.answer("payments", "own", "Split every bill above ₪200.")
        self.assertFalse(self.wants("payment_plan"))
        self.assertEqual(ask.load()[0]["decision"], "own")

    def test_no_test_call_punishes_rookie_for_a_rule_of_the_trainers_own(self):
        """They ask for five years, as the calls do. Rookie would be marked wrong for doing what it was told."""
        write_json(state_dir() / "drill.json", {"results": []})
        self.answer("late-fees", "new_rule", "Cancel the late fee for customers of 10 or more years.")
        self.assertFalse((state_dir() / "drill.json").exists())             # it was graded before this answer
        self.assertEqual({s.kind for s in suite("visible")}, set(KINDS) - {"late_fee_loyal", "late_fee_new"})
        with self.assertRaisesRegex(Trouble, "about late fees were left out"):
            exam("late-fees")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            main(["drill", "--provider", "standin"])
        self.assertIn("Test calls about late fees were left out", " ".join(said.getvalue().split()))
        self.assertIn("of 18 went right", said.getvalue())
        self.wants("usage_alert")
        result = fix.repair(fix.saved_mistake(self.root), self.settings, self.model, None, root=self.root)
        self.assertIn("about late fees were left out", pulls.text(result))
        self.answer("late-fees", "calls")
        self.assertEqual(len(suite("visible")), 22)
