"""Remembers how test calls ended, so a call runs again only if something it read has changed.

Rookie opens its skills during the call. If the rules in every skill it opened are still the same,
the model would see exactly the same text again, so the old result still holds.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from . import skills as skill_files
from .config import WORLD_DIR, Trouble, read_json, state_dir, write_json

# What Rookie reads and may do, how the model is asked, the callers and the grading. After a change there, no old
# result counts.
CODE = [*(Path(__file__).with_name(name) for name in
          ("loop.py", "caller.py", "answers.py", "lines.py", "hearing.py", "tools.py", "skills.py", "gate.py",
           "models.py", "standin.py", "drill.py")),
        WORLD_DIR / "permissions.json"]
_one_at_a_time = threading.Lock()      # test calls run side by side and share the file


def _mark(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def _rules(skill) -> str:
    return _mark([rule.line() for rule in skill.rules])


class Memory:
    def __init__(self, settings, file: str = "results-cache.json"):
        self.path = state_dir() / file
        self.models = [settings.provider, settings.model, settings.customer_model, settings.effort]
        self.code = [path.read_text(encoding="utf-8") for path in CODE]

    def _load(self) -> dict:
        try:
            return read_json(self.path, dict) or {}
        except Trouble:                        # damaged: the calls just run again
            return {}

    def _place(self, scenario, skills: dict) -> str:
        listing = [[s.name, s.description] for s in skills.values()]      # every call starts with it
        return _mark(self.models, self.code, listing, scenario.to_dict())

    def known(self, scenario, skills_dir) -> list | None:
        """What went wrong in that call with these skills. None means it has to run."""
        skills = skill_files.load_all(skills_dir)
        with _one_at_a_time:
            saved = self._load()
        for old in saved.get(self._place(scenario, skills), []):
            if all(_rules(skills[name]) == rules for name, rules in old["opened"].items()):
                return old["problems"]
        return None

    def remember(self, results: list, skills_dir) -> None:
        skills = skill_files.load_all(skills_dir)
        self._add({self._place(r.scenario, skills): [{
            "opened": {e["name"]: _rules(skills[e["name"]]) for e in r.trace.events if e["kind"] == "skill"},
            "problems": r.problems}] for r in results})

    def take_over(self, other: Memory) -> None:
        self._add(other._load())

    def _add(self, found: dict) -> None:
        with _one_at_a_time:
            saved = self._load()
            for place, new in found.items():
                opened = [one["opened"] for one in new]
                saved[place] = [*new, *(old for old in saved.get(place, []) if old["opened"] not in opened)]
            write_json(self.path, saved, indent=None)                      # newest first
