import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rookie import ask, config, fix, pulls, shadow, skills, tools
from rookie.models import Reply, ToolCall
from rookie.scenarios import decisions
from rookie.standin import StandInModel


def customer(phone="050-000-0001"):
    records = json.loads((config.WORLD_DIR / "customers.json").read_text(encoding="utf-8"))
    return next(r for r in records if r["phone"] == phone)


def newcomers(folder):
    """The same customers, but the first has had only one bill, and the second none yet."""
    everyone = json.loads((config.WORLD_DIR / "customers.json").read_text(encoding="utf-8"))
    everyone[0]["bills"], everyone[1]["bills"] = everyone[0]["bills"][-1:], []
    (folder / "customers.json").write_text(json.dumps(everyone), encoding="utf-8")
    return mock.patch.object(tools, "WORLD_DIR", folder)


def answer_from_key(number, total, finding, text):
    return decisions()[ask.habit_of(finding)], "", "from the answer key"


def trained(folder) -> Path:
    """What Rookie knows after its first day, if the trainer gives the answers in the key."""
    skills.copy_folder(config.DAY_ONE_DIR, folder)
    findings, _ = shadow.learn(StandInModel())
    shadow.apply(findings, folder)
    ask.apply(ask.interview(findings, answer_from_key), folder)
    return folder


def program(folder) -> None:
    """The program without any rules, for a test that starts it as a person does."""
    for name in ("rookie", "world"):
        shutil.copytree(config.ROOT / name, folder / name, ignore=shutil.ignore_patterns("__pycache__"))


class Script:
    """A model that does exactly what the test says, whatever Rookie's code answers."""

    model = "stand-in"

    def __init__(self, *replies, forever=None):
        self.replies, self.forever = list(replies), forever
        self.results, self.said = [], []

    def chat(self, system, tools):
        return self

    def say(self, text):
        self.said.append(text)

    def add_results(self, results):
        self.results += results

    def step(self):
        return self.replies.pop(0) if self.replies else self.forever or Reply("Done.", model="stand-in")


def use(*calls):
    return Reply(tool_calls=[ToolCall(f"c{i}", name, args) for i, (name, args) in enumerate(calls)],
                 stop="tools", model="stand-in")


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout


class RepoTest(unittest.TestCase):
    """A throwaway git repository with day-one skills, and an empty state folder."""

    def folder(self) -> Path:
        path = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, path, True)
        return path

    def setUp(self):
        patch = mock.patch.dict(os.environ, ROOKIE_STATE=str(self.folder()))
        patch.start()
        self.addCleanup(patch.stop)
        self.root = self.folder()
        shutil.copytree(config.DAY_ONE_DIR, self.root / "skills")
        (self.root / "tests" / "regressions").mkdir(parents=True)
        (self.root / "tests" / "regressions" / ".gitkeep").touch()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "day one")
        self.settings = config.load("standin")


def check(name, conclusion):
    status = "completed" if conclusion else "in_progress"
    return {"name": name, "status": status, "conclusion": conclusion, "html_url": "https://ci"}


PASSED, FAILED, RUNNING = [check("test", "success")], [check("test", "failure")], [check("test", None)]


class FakeGitHub:
    """Answers the REST calls pulls.py makes. Merging really merges, in a bare repository."""

    def __init__(self, remote, workshop):
        self.remote, self.workshop = remote, workshop
        self.pulls, self.comments, self.checks = {}, [], [PASSED]
        self.down = False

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
        if path.startswith("pulls?"):
            branch = path.partition("&head={owner}:")[2]
            return [pull for pull in self.pulls.values() if (pull["head"], pull["state"]) == (branch, "open")]
        if self.down:
            raise fix.FixError("gh api repos/{owner}/{repo}/pulls failed: error connecting to api.github.com")
        if path == "pulls":
            number = len(self.pulls) + 1
            self.pulls[number] = dict(fields, number=number, state="open", merged=False, merged_at=None,
                                      html_url=f"https://github.com/example/rookie/pull/{number}")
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


class GitHubTest(RepoTest):
    """The same repository, pushed to a pretend GitHub."""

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
