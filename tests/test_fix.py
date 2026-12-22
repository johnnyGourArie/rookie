"""Self-repair on a throwaway git repository, with the scripted model."""
import contextlib
import io
import json
import unittest
from collections import Counter
from unittest import mock

from rookie import config, drill, fix, guard, models, pulls, shadow
from rookie.__main__ import main
from rookie.config import state_dir
from rookie.scenarios import regressions, suite
from rookie.standin import StandInModel

from .helpers import RepoTest, git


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
        self.assertEqual(sorted(changed), ["skills/late-fees.md", "tests/regressions/R%s.json"
                                           % case.scenario.id[1:], "tests/saved_answers.jsonl"])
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

    def test_a_fix_that_breaks_other_calls_is_refused(self):
        case = self.failed_test_call()
        result = fix.repair(case, self.settings, CancelsEverything(), None, root=self.root)
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 3)
        self.assertIn("broke late_fee_new", result.check.failure)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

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
        events = [{"kind": "call_start", "call": "x", "phone": "050-000-0001"},
                  {"kind": "caller", "text": "What is this extra charge?"},
                  {"kind": "caller", "text": "3815"},
                  {"kind": "caller", "text": "Can you cancel it?"},
                  {"kind": "caller", "text": "bye"},
                  {"kind": "call_end", "actions": [], "reason": "late_fee", "handed_over": False,
                   "violations": [], "at": 1000.0}]
        case = fix.from_call(events, ["waive_late_fee"], "late_fee", False, "Five years or more.",
                             root=self.root)
        self.assertEqual(case.problems, ["missing waive_late_fee"])
        self.assertEqual(case.scenario.expected, [["waive_late_fee", "2026-12"]])
        self.assertEqual((case.scenario.opening, case.scenario.lines),
                         ("What is this extra charge?", ["Can you cancel it?"]))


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
