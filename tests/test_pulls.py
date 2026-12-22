"""The trainer's yes or no to a fix, with a stand-in for GitHub."""
import json
from dataclasses import asdict
from datetime import datetime, timezone
from unittest import mock

from rookie import drill, fix, pulls, shadow
from rookie.config import state_dir
from rookie.scenarios import suite
from rookie.standin import StandInModel

from .helpers import FAILED, PASSED, RUNNING, GitHubTest, git


class PullRequests(GitHubTest):
    def open_one(self):
        model = StandInModel()
        failed = next(s for s in suite("visible") if s.kind == "late_fee_loyal")
        report = drill.run([failed], model, self.root / "skills", self.settings, traces="pulls-test")
        case = fix.from_drill(report.to_dict(), state_dir() / "traces" / "pulls-test", self.settings,
                              root=self.root)
        (state_dir() / "mistake.json").write_text(json.dumps(asdict(case)), encoding="utf-8")
        with mock.patch.object(fix, "suite", lambda split: suite(split, 1)):      # half the calls
            result = fix.repair(case, self.settings, model, None, root=self.root)
        return pulls.publish(result, self.root, open_pr=True)

    def rules(self):
        return (self.root / "skills" / "late-fees.md").read_text(encoding="utf-8")

    def test_yes_waits_for_the_tests_on_github_and_then_merges(self):
        record = self.open_one()
        body = self.github.pulls[1]["body"]
        for part in ("What went wrong", "Caller:", "| the failed call | no | yes |", "```diff"):
            self.assertIn(part, body)
        self.assertEqual(git(self.root, "log", "-1", "--format=%an", record["branch"]).strip(), "Rookie")
        with self.assertRaisesRegex(fix.FixError, "still waiting for your answer"):
            pulls.check_ready(self.root, pr=True)

        self.github.checks = [[], RUNNING, RUNNING, PASSED]
        waits = []
        pulls.approve(root=self.root, progress=lambda kind, **data: waits.append((data["done"], data["total"])))
        self.assertEqual(waits, [(0, 0), (0, 1), (0, 1)])
        self.assertTrue(self.github.pulls[1]["merged"])
        self.assertIn("[mistake R001]", self.rules())
        self.assertFalse((state_dir() / "mistake.json").exists())
        pulls.check_ready(self.root, pr=True)

        # Studying again keeps the approved change, but not answers given with other skills.
        self.assertTrue((self.root / "tests" / "saved_answers.jsonl").exists())
        shadow.study(StandInModel(), self.root / "skills")
        pulls.commit_learning(self.root)
        self.assertIn("[mistake R001]", self.rules())
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        self.assertNotIn("saved_answers", git(self.root, "ls-files"))

    def test_yes_is_not_enough_when_the_tests_fail_or_the_branch_was_changed(self):
        record = self.open_one()
        self.github.checks = [FAILED]
        with self.assertRaisesRegex(fix.FixError, "tests failed on GitHub"):
            pulls.approve(root=self.root)

        self.github.checks = [PASSED]
        git(self.root, "checkout", "-q", record["branch"])
        (self.root / "grading.py").write_text("passed = True\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "an easier exam")
        git(self.root, "push", "-q", "origin", record["branch"])
        git(self.root, "checkout", "-q", "main")
        with self.assertRaisesRegex(fix.FixError, "grading.py: Rookie may not change this file"):
            pulls.approve(root=self.root)
        self.assertFalse(self.github.pulls[1]["merged"])
        self.assertIn("Never cancel", self.rules())

    def test_an_answer_given_on_the_website_counts(self):
        self.open_one()
        self.github.merge(1)
        record = pulls.approve(root=self.root)
        merged = datetime(2026, 12, 22, 10, tzinfo=timezone.utc).timestamp()
        self.assertEqual(record["approved_at"], merged)
        self.assertIn("[mistake R001]", self.rules())

    def test_no_closes_it_and_the_reason_goes_into_the_next_try(self):
        added = self.open_one()["added"]
        record = pulls.reject(why="Only once a year.", root=self.root)
        self.assertEqual(self.github.pulls[1]["state"], "closed")
        self.assertEqual(self.github.comments, ["Rejected: Only once a year."])
        self.assertEqual(git(self.root, "branch", "--list", record["branch"]), "")
        again = fix.saved_mistake(self.root)
        self.assertIn("Only once a year.", again.note)
        self.assertTrue(added and all(rule in again.note for rule in added))       # and what was turned down
        self.assertEqual(again.scenario.id, "R002")
        pulls.check_ready(self.root, pr=True)

    def test_a_pull_request_needs_a_pushed_main(self):
        git(self.root, "commit", "-q", "--allow-empty", "-m", "not pushed")
        with self.assertRaisesRegex(fix.FixError, "Push main first"):
            pulls.check_ready(self.root, pr=True)
        git(self.root, "remote", "rename", "origin", "elsewhere")
        with self.assertRaisesRegex(fix.FixError, "on GitHub first"):
            pulls.check_ready(self.root, pr=True)
