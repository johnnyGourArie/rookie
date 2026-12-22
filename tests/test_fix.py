"""Self-repair on a throwaway git repository, with the scripted model."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rookie import config, drill, fix, guard, models, shadow
from rookie.config import state_dir
from rookie.scenarios import regressions, suite
from rookie.standin import StandInModel


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout


class CancelsEverything(StandInModel):
    """Proposes a fix that passes the failed call and breaks others."""

    def structured(self, system, prompt, schema, effort="high"):
        data = {"skill": "late-fees", "remove_rules": ["Never cancel a late fee."],
                "add_rules": ["Cancel the late fee for anyone who has one."], "why": "Be kind."}
        return data, models.Reply(model=self.model)


class SelfRepair(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        shutil.copytree(config.DAY_ONE_DIR, self.root / "skills")
        (self.root / "tests" / "regressions").mkdir(parents=True)
        (self.root / "tests" / "regressions" / ".gitkeep").touch()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "day one")
        self.settings = config.load("standin")
        self.model = StandInModel()

    def failed_test_call(self):
        report = drill.run(suite("visible"), self.model, self.root / "skills", self.settings,
                           traces="fix-test")
        return fix.from_drill(report.to_dict(), state_dir() / "traces" / "fix-test", root=self.root)

    def test_mistake_to_test_to_branch_to_approval(self):
        fix.check_clean(self.root)
        case = self.failed_test_call()
        result = fix.repair(case, self.settings, self.model, None, root=self.root)
        self.assertTrue(result.ok, result.check and result.check.failure)
        before, after = result.check.before, result.check.after
        self.assertEqual((before["visible test calls"], after["visible test calls"]),
                         ((16, 22), (18, 22)))

        record = fix.publish(result, root=self.root)
        self.assertNotIn("mistake", (self.root / "skills" / "late-fees.md").read_text())
        changed = git(self.root, "diff", "--name-only", "main", record["branch"]).split()
        self.assertEqual(sorted(changed), ["skills/late-fees.md", "tests/regressions/R%s.json"
                                           % case.scenario.id[1:], "tests/saved_answers.jsonl"])
        self.assertEqual(guard.check("main", record["branch"], self.root), [])

        fix.approve(record["id"], root=self.root)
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

    def test_a_fix_that_breaks_other_calls_is_refused(self):
        case = self.failed_test_call()
        result = fix.repair(case, self.settings, CancelsEverything(), None, root=self.root)
        self.assertFalse(result.ok)
        self.assertEqual(result.attempts, 3)
        self.assertIn("broke late_fee_new", result.check.failure)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_a_pull_request_needs_a_pushed_main(self):
        with mock.patch.object(fix.shutil, "which", return_value="/usr/bin/gh"):
            with self.assertRaisesRegex(fix.FixError, "on GitHub first"):
                fix.check_clean(self.root, pr=True)
            remote = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, remote, True)
            git(remote, "init", "-q", "--bare")
            git(self.root, "remote", "add", "origin", str(remote))
            git(self.root, "push", "-q", "-u", "origin", "main")
            fix.check_clean(self.root, pr=True)
            git(self.root, "commit", "-q", "--allow-empty", "-m", "not pushed")
            with self.assertRaisesRegex(fix.FixError, "Push main first"):
                fix.check_clean(self.root, pr=True)

    def test_uncommitted_skills_are_refused(self):
        (self.root / "skills" / "credits.md").write_text("changed", encoding="utf-8")
        with self.assertRaises(fix.FixError):
            fix.check_clean(self.root)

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
