"""python3 run.py REPO SIZE : the loop on a live page of that repo, with the scripted model"""
import json, shutil, sys, unittest
from pathlib import Path
repo, size = Path(sys.argv[1]).resolve(), sys.argv[2]
sys.path.insert(0, str(repo))
from tests import browser                                  # noqa
from tests.helpers import RepoTest                         # noqa
class Loop(browser.Story, RepoTest):
    def test_loop(self):
        print(json.dumps(self.play("startloop.js", size=size), indent=1, ensure_ascii=False)[:6000])
sys.argv = sys.argv[:1]
unittest.main()
