"""The trainer's yes or no to a fix, with a stand-in for GitHub."""
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from unittest import mock

from rookie import config, drill, fix, pulls, shadow
from rookie.config import state_dir
from rookie.scenarios import suite
from rookie.standin import StandInModel

from .helpers import FAILED, PASSED, RUNNING, GitHubTest, check, git


class PullRequests(GitHubTest):
    def repaired(self):
        model = StandInModel()
        failed = next(s for s in suite("visible") if s.kind == "late_fee_loyal")
        report = drill.run([failed], model, self.root / "skills", self.settings, traces="pulls-test")
        case = fix.from_drill(report.to_dict(), state_dir() / "traces" / "pulls-test", self.settings,
                              root=self.root)
        (state_dir() / "mistake.json").write_text(json.dumps(asdict(case)), encoding="utf-8")
        with mock.patch.object(fix, "suite", lambda split: suite(split, 1)):      # half the calls
            return fix.repair(case, self.settings, model, None, root=self.root)

    def open_one(self):
        return pulls.publish(self.repaired(), self.root, open_pr=True)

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
        self.open_one()
        record = pulls.reject(why="Only once a year.", root=self.root)
        self.assertEqual(self.github.pulls[1]["state"], "closed")
        self.assertEqual(self.github.comments, ["Rejected: Only once a year."])
        self.assertEqual(git(self.root, "branch", "--list", record["branch"]), "")
        again = fix.saved_mistake(self.root)
        self.assertEqual(again.tried, [dict(record["change"], by="trainer", why="Only once a year.")])
        self.assertEqual(again.scenario.id, "R002")
        pulls.check_ready(self.root, pr=True)

    def test_a_pull_request_needs_a_pushed_main(self):
        git(self.root, "commit", "-q", "--allow-empty", "-m", "not pushed")
        with self.assertRaisesRegex(fix.FixError, "Push main first"):
            pulls.check_ready(self.root, pr=True)
        git(self.root, "remote", "rename", "origin", "elsewhere")
        with self.assertRaisesRegex(fix.FixError, "on GitHub first"):
            pulls.check_ready(self.root, pr=True)

    def test_a_repair_survives_when_github_does_not_answer(self):
        self.github.down = True
        record = self.open_one()
        self.assertIn("did not get to GitHub", record["problem"])
        self.assertEqual((pulls.pending()[0]["id"], pulls.pending()[0]["number"]), ("R001", None))
        self.assertIn(record["branch"], git(self.root, "branch", "--list", record["branch"]))
        self.assertIn(record["branch"], git(self.root, "ls-remote", "origin"))        # only the last step was missing

        self.github.down = False
        for _ in range(2):          # and if the answer from GitHub got lost, there is still only one
            again = pulls.put_on_github(pulls.pending()[0], self.root)
        self.assertEqual((again["number"], len(self.github.pulls)), (1, 1))
        self.assertIn("**What went wrong**", self.github.pulls[1]["body"])
        pulls.approve(root=self.root)
        self.assertIn("[mistake R001]", self.rules())

    def branches(self):
        return git(self.root, "ls-remote", "origin") + git(self.root, "branch", "--all")

    def test_no_branch_is_left_behind(self):
        for answer in (pulls.reject, pulls.approve):
            with self.subTest(answer=answer.__name__):
                record = self.open_one()
                self.assertEqual(self.branches().count(record["branch"]), 3)      # here, there, and what we know of it
                answer(root=self.root)
                self.assertNotIn("rookie/", self.branches())

    def test_a_change_that_the_guard_refuses_leaves_nothing_behind(self):
        result, refused = self.repaired(), ["grading.py: Rookie may not change this file"]
        with mock.patch.object(pulls.guard, "check", return_value=refused), \
                self.assertRaisesRegex(fix.FixError, "may not change this file"):
            pulls.publish(result, self.root)
        self.assertEqual((self.branches().count("rookie/"), pulls.pending()), (0, []))
        self.assertEqual(len(git(self.root, "worktree", "list").splitlines()), 1)

    def test_another_check_does_not_stand_in_for_the_tests(self):
        self.open_one()
        spelling = check("spelling", "success")
        self.github.checks = [[spelling], [spelling, *RUNNING], [spelling, *PASSED]]
        waits = []
        pulls.approve(root=self.root, progress=lambda kind, **data: waits.append((data["done"], data["total"])))
        self.assertEqual(waits, [(1, 1), (1, 2)])
        workflow = (config.ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
        self.assertRegex(workflow, rf"(?m)^  {pulls.TESTS}:$")

    def test_tests_that_were_skipped_did_not_pass(self):
        self.open_one()
        self.github.checks = [[check("test", "skipped"), check("spelling", "neutral")]]
        with self.assertRaisesRegex(fix.FixError, "tests failed on GitHub"):
            pulls.approve(root=self.root)

    def test_closed_on_the_website_is_a_no(self):
        record = self.open_one()
        self.github.pulls[1]["state"] = "closed"
        with self.assertRaisesRegex(fix.FixError, "closed on GitHub"):
            pulls.approve(root=self.root)
        self.assertEqual(fix.saved_mistake(self.root).tried, [dict(record["change"], by="trainer", why="")])
        self.assertNotIn("rookie/", self.branches())
        pulls.check_ready(self.root, pr=True)

    def test_too_late_for_a_no(self):
        self.open_one()
        self.github.merge(1)
        with self.assertRaisesRegex(fix.FixError, "Too late for a no"):
            pulls.reject(root=self.root)
        pulls.approve(root=self.root)
        self.assertIn("[mistake R001]", self.rules())

    def test_what_a_caller_says_calls_nobody_on_github(self):
        said = "fixes #12, @dana, see https://github.com/example/rookie/issues/3 or gh-4\n```\n<img src=x>"
        safe = pulls.harmless(said)
        self.assertEqual(safe.replace("\u2060", ""), " ".join(said.split()))
        for part in ("#12", "@dana", "://", "gh-4", "<img", "\n"):
            self.assertNotIn(part, safe)
        result = self.repaired()
        result.case.note, result.proposal["why"], result.case.transcript[0] = said, said, f"Caller: {said}"
        body = pulls.text(result)
        for part in ("#12", "@dana", "gh-4", "<img", "\n```\n<"):
            self.assertNotIn(part, body)
        self.assertEqual(body.count("\n```"), 4)              # two boxes, and nothing gets out of them

    def test_only_what_rookie_wrote_is_committed(self):
        (self.root / "tests" / "my_own.py").write_text("half done", encoding="utf-8")
        (self.root / "skills" / "late-fees.md").write_text(self.rules() + "- Be kind. [trainer]\n", encoding="utf-8")
        pulls.commit_learning(self.root)
        self.assertEqual(git(self.root, "status", "--porcelain").split(), ["??", "tests/my_own.py"])
        pulls.check_ready(self.root)                          # and it is no reason to refuse a repair

    def test_git_never_waits_for_a_password(self):
        script = "import os, sys; print(os.environ['GIT_TERMINAL_PROMPT'], repr(sys.stdin.read()))"
        self.assertEqual(pulls._run([sys.executable, "-c", script], self.root), "0 ''")
        with mock.patch.object(pulls, "AT_MOST", 0.5), self.assertRaisesRegex(fix.FixError, "did not end within"):
            pulls._run([sys.executable, "-c", "import time; time.sleep(30)"], self.root)
        git(self.root, "remote", "set-url", "--push", "origin", str(self.root / "nowhere"))
        with self.assertRaisesRegex(fix.FixError, "gh auth setup-git"):         # before any money is spent
            pulls.check_ready(self.root, pr=True)
