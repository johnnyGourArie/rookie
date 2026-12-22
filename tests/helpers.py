import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rookie import config
from rookie.models import Reply, ToolCall


def customer(phone="050-000-0001"):
    records = json.loads((config.WORLD_DIR / "customers.json").read_text(encoding="utf-8"))
    return next(r for r in records if r["phone"] == phone)


class Script:
    """A model that does exactly what the test says, whatever Rookie's code answers."""

    model = "stand-in"

    def __init__(self, *replies, forever=None):
        self.replies, self.forever = list(replies), forever
        self.results = []

    def chat(self, system, tools):
        return self

    def say(self, text):
        pass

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
