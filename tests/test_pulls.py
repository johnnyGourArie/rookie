"""The trainer's yes or no to a fix, with a stand-in for GitHub."""
import json
from dataclasses import asdict
from datetime import datetime, timezone
from unittest import mock

from rookie import drill, fix, pulls, shadow
from rookie.config import state_dir
from rookie.scenarios import suite
from rookie.standin import StandInModel

from .helpers import RepoTest, git

PASSED = [{"status": "completed", "conclusion": "success", "html_url": "https://ci"}]
FAILED = [{"status": "completed", "conclusion": "failure", "html_url": "https://ci"}]
RUNNING = [{"status": "in_progress", "conclusion": None, "html_url": "https://ci"}]


class FakeGitHub:
    """Answers the REST calls pulls.py makes. Merging really merges, in a bare repository."""

    def __init__(self, remote, workshop):
        self.remote, self.workshop = remote, workshop
        self.pulls, self.comments, self.checks = {}, [], [PASSED]

    def head(self, number):
        return git(self.remote, "rev-parse", self.pulls[number]["head"]).strip()

    def merge(self, number):
        pull = self.pulls[number]
        git(self.workshop, "fetch", "-q", "origin")
        git(self.workshop, "checkout", "-q", "-B", "main", "origin/main")
        git(self.workshop, "merge", "-q", "--no-ff", "-m", "merged", f"origin/{pull['head']}")
        git(self.workshop, "push", "-q", "origin", "main")
        pull.update(merged=True, state="closed", merged_at="2026-12-22T10:00:00Z")

    def __call__(self, root, path="", method="GET", **fields):
        if not path:
            return {"permissions": {"push": True}}
        if path == "pulls":
            number = len(self.pulls) + 1
            self.pulls[number] = dict(fields, number=number, state="open", merged=False, merged_at=None,
                                      html_url=f"https://github.test/pull/{number}")
            return self.pulls[number]
        kind, name, *rest = path.split("/")
        if kind == "commits":
            return {"check_runs": self.checks.pop(0) if len(self.checks) > 1 else self.checks[0]}
        number = int(name)
        if kind == "issues":
            self.comments.append(fields["body"])
        elif rest == ["merge"]:
            if fields["sha"] != self.head(number):
                raise fix.FixError("Head branch was modified.")
            self.merge(number)
        elif method == "PATCH":
            self.pulls[number].update(fields)
        return dict(self.pulls[number], head={"sha": self.head(number)})


class PullRequests(RepoTest):
    def setUp(self):
        super().setUp()
        self.remote, workshop = self.folder(), self.folder()
        git(self.remote, "init", "-q", "--bare", "-b", "main")
        git(self.root, "remote", "add", "origin", str(self.remote))
        self.github = FakeGitHub(self.remote, workshop)
        for patch in (mock.patch.object(pulls, "_github", self.github),
                      mock.patch.object(pulls, "PAUSE", 0),
                      mock.patch.object(pulls.shutil, "which", return_value="gh")):
            patch.start()
            self.addCleanup(patch.stop)
        git(self.root, "push", "-q", "-u", "origin", "main")
        git(workshop, "clone", "-q", str(self.remote), ".")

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
        self.open_one()
        record = pulls.reject(why="Only once a year.", root=self.root)
        self.assertEqual(self.github.pulls[1]["state"], "closed")
        self.assertEqual(self.github.comments, ["Rejected: Only once a year."])
        self.assertEqual(git(self.root, "branch", "--list", record["branch"]), "")
        again = fix.saved_mistake(self.root)
        self.assertIn("Only once a year.", again.note)
        self.assertEqual(again.scenario.id, "R002")
        pulls.check_ready(self.root, pr=True)

    def test_a_pull_request_needs_a_pushed_main(self):
        git(self.root, "commit", "-q", "--allow-empty", "-m", "not pushed")
        with self.assertRaisesRegex(fix.FixError, "Push main first"):
            pulls.check_ready(self.root, pr=True)
        git(self.root, "remote", "rename", "origin", "elsewhere")
        with self.assertRaisesRegex(fix.FixError, "on GitHub first"):
            pulls.check_ready(self.root, pr=True)
