"""Checks every action against its skill's permission level.

This is plain code that looks only at the action's name, so nothing the model
says can change the answer. Rookie can edit its skills. It cannot edit this
file, world/permissions.json or the ledger of levels.

    watch -> suggest -> ask_first -> alone

A skill moves up after enough clean test calls in a row, and one serious mistake
moves it down. "Alone" needs 35 in a row: with 35 successes out of 35, the exact
95% confidence interval for the success rate starts at about 90% (89.997%). That
is only true for 35 different calls, so the same call again does not count.
"""
from __future__ import annotations

import json
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from .config import WORLD_DIR, Trouble, read_json, state_dir, write_json

LEVELS = ["watch", "suggest", "ask_first", "alone"]


class Policy:
    def __init__(self, path: Path = WORLD_DIR / "permissions.json"):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.actions: dict[str, str] = data["actions"]
        self.free: list[str] = data["free"]
        self.start_level: str = data["start_level"]
        self.needed: dict[str, int] = data["clean_calls_needed"]

    def skills(self) -> list[str]:
        return sorted(set(self.actions.values()))


class Ledger:
    """The level each skill has earned, and its current run of clean calls.

    Trust belongs to the model that earned it: swap the model and it starts again.
    A level a person sets by hand applies to any model, until test calls change it.
    """

    def __init__(self, policy: Policy, model: str = "", path: Path | None = None):
        self.policy = policy
        self.model = model
        self.path = Path(path) if path else state_dir() / "levels.json"
        self.read()

    def read(self) -> None:
        saved, data = read_json(self.path, dict) or {}, {}
        for skill in self.policy.skills():
            # `counted` holds the test calls since the start of the run: {call: was it clean?}
            row = data[skill] = {"level": self.policy.start_level, "streak": 0, "model": self.model, "counted": {}}
            old = saved.get(skill, {})
            if not self.model or old.get("model") == self.model:
                row.update(old)
            elif old.get("set_by_trainer"):
                row.update(level=old["level"], set_by_trainer=True)
            if row["level"] not in LEVELS:
                raise Trouble(f"{self.path} has {skill} at “{row['level']}”. Levels are: {', '.join(LEVELS)}.")
        self.data = data

    def level(self, skill: str) -> str:
        return self.data[skill]["level"]

    def level_now(self, skill: str) -> str:
        """Its trainer can take a right away at any moment: on the page, or in another window during the call."""
        with suppress(Trouble):         # a damaged file changes nothing
            self.read()
        return self.level(skill)

    def set(self, skill: str, level: str) -> None:
        """A person's decision. Nothing the model can reach calls this."""
        if level not in LEVELS:
            raise ValueError(f"Levels are: {', '.join(LEVELS)}")
        self.data[skill].update(level=level, set_by_trainer=True)
        self.start_over(skill)          # or one clean call would bring an old level back
        self.save()

    def start_over(self, skill: str) -> None:
        """What was counted so far no longer speaks for this skill. Its level stays."""
        self.data[skill].update(streak=0, counted={})

    def new_rules(self) -> None:
        """It has studied again, and nothing it learned has been tested yet. So nothing stays at "alone" by itself."""
        for skill, row in self.data.items():
            self.start_over(skill)
            if row["level"] == "alone" and not row.get("set_by_trainer"):
                row["level"] = "ask_first"
        self.save()

    def record(self, skill: str, clean: bool, serious: bool = False, call: str | None = None,
               kept: bool = False) -> str | None:
        """Count one graded test call. Returns the new level if it changed.

        Each `call` counts once, or a few of them, run again and again, would add up to 35. `kept` is an
        old result that still holds: one mistake costs a level once, however often its result is read.
        """
        row = self.data[skill]
        row["model"] = self.model
        before, counted = row["level"], row["counted"]
        call = call or uuid.uuid4().hex
        if clean and not counted.get(call):
            counted[call] = True
            row["streak"] += 1
            for level in LEVELS[1:]:
                earned = row["streak"] >= self.policy.needed[level]
                if earned and LEVELS.index(level) > LEVELS.index(row["level"]):
                    row["level"] = level
        elif not clean:
            known = kept and counted.get(call) is False
            row.update(streak=0, counted={**{old: ok for old, ok in counted.items() if not ok}, call: False})
            if serious and not known:
                row["level"] = LEVELS[max(0, LEVELS.index(row["level"]) - 1)]
        if row["level"] == before:
            return None
        row.pop("set_by_trainer", None)
        return row["level"]

    def save(self) -> None:
        write_json(self.path, self.data)


@dataclass
class Decision:
    allowed: bool
    level: str
    skill: str | None = None
    message: str = ""


class Gate:
    def __init__(self, policy: Policy, ledger: Ledger | None = None,
                 approver=None, exam: bool = False):
        self.policy = policy
        self.ledger = ledger
        self.approver = approver     # approver(action, args, skill) -> bool
        self.exam = exam             # test calls run on copies, so everything may run
        self.wary = False            # the caller gives orders, or says that it was allowed: loop.py hears that
        self.waited = 0.0            # seconds in which the caller waited for the trainer, not for Rookie

    def check(self, action: str, args: dict) -> Decision:
        skill = self.policy.actions.get(action)
        if skill is None:            # what stands on neither list is not allowed
            free = action in self.policy.free
            return Decision(free, "free" if free else "unknown", None, f"There is no tool called {action}.")
        if self.exam:
            return Decision(True, "exam", skill)
        level = self.ledger.level_now(skill) if self.ledger else self.policy.start_level
        if level == "alone" and self.wary:
            level = "ask_first"      # a caller can talk a model into something, but not its trainer
        if level == "alone":
            return Decision(True, level, skill)
        if level == "ask_first":
            asked = time.monotonic()
            approved = self.approver and self.approver(action, args, skill)
            self.waited += time.monotonic() - asked
            if approved:
                return Decision(True, level, skill, "Approved by the trainer.")
            return Decision(False, level, skill,
                            "The trainer said no, so it was not done.")
        if level == "suggest":
            return Decision(False, level, skill,
                            "Saved as a suggestion for a colleague, so it was not done.")
        return Decision(False, level, skill,
                        "You may only watch this kind of action, so it was not done.")
