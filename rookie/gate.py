"""Checks every action against its skill's permission level.

This is plain code that looks only at the action's name, so nothing the model
says can change the answer. Rookie can edit its skills. It cannot edit this
file, world/permissions.json or the ledger of levels.

    watch -> suggest -> ask_first -> alone

A skill moves up after enough clean test calls in a row, and one serious mistake
moves it down. "Alone" needs 35 in a row: with 35 successes out of 35, the exact
95% confidence interval for the success rate starts at about 90% (89.997%).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import WORLD_DIR, state_dir

LEVELS = ["watch", "suggest", "ask_first", "alone"]


def lower_bound(clean: int, confidence: float = 0.95) -> float:
    """Lowest success rate consistent with `clean` successes and no failure."""
    return 0.0 if clean <= 0 else ((1 - confidence) / 2) ** (1 / clean)


class Policy:
    def __init__(self, path: Path = WORLD_DIR / "permissions.json"):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.actions: dict[str, str] = data["actions"]
        self.start_level: str = data["start_level"]
        self.needed: dict[str, int] = data["clean_calls_needed"]

    def skills(self) -> list[str]:
        return sorted(set(self.actions.values()))


class Ledger:
    """The level each skill has earned, and its current run of clean calls.

    Trust belongs to the model that earned it: swap the model and it starts again.
    A level a person sets by hand applies to any model.
    """

    def __init__(self, policy: Policy, model: str = "", path: Path | None = None):
        self.policy = policy
        self.model = model
        self.path = Path(path) if path else state_dir() / "levels.json"
        saved = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.data = {}
        for skill in policy.skills():
            row = saved.get(skill)
            keep = row and (not model or row.get("set_by_trainer") or row.get("model") == model)
            self.data[skill] = row if keep else {"level": policy.start_level, "streak": 0,
                                                 "model": model}

    def level(self, skill: str) -> str:
        return self.data[skill]["level"]

    def set(self, skill: str, level: str) -> None:
        """A person's decision. Nothing the model can reach calls this."""
        if level not in LEVELS:
            raise ValueError(f"Levels are: {', '.join(LEVELS)}")
        self.data[skill].update(level=level, set_by_trainer=True)
        self.save()

    def record(self, skill: str, clean: bool, serious: bool = False) -> str | None:
        """Count one graded test call. Returns the new level if it changed."""
        row = self.data[skill]
        row["model"] = self.model
        row.pop("set_by_trainer", None)
        before = row["level"]
        if clean:
            row["streak"] += 1
            for level in LEVELS[1:]:
                earned = row["streak"] >= self.policy.needed[level]
                if earned and LEVELS.index(level) > LEVELS.index(row["level"]):
                    row["level"] = level
        else:
            row["streak"] = 0
            if serious:
                row["level"] = LEVELS[max(0, LEVELS.index(row["level"]) - 1)]
        return row["level"] if row["level"] != before else None

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")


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

    def check(self, action: str, args: dict) -> Decision:
        skill = self.policy.actions.get(action)
        if skill is None:
            return Decision(True, "free")
        if self.exam:
            return Decision(True, "exam", skill)
        level = self.ledger.level(skill) if self.ledger else self.policy.start_level
        if level == "alone":
            return Decision(True, level, skill)
        if level == "ask_first":
            if self.approver and self.approver(action, args, skill):
                return Decision(True, level, skill, "Approved by the trainer.")
            return Decision(False, level, skill,
                            "The trainer said no. Tell the caller it was not done.")
        if level == "suggest":
            return Decision(False, level, skill,
                            "Saved as a suggestion for a colleague. Do not say it is done.")
        return Decision(False, level, skill,
                        "You may only watch this kind of action. Tell the caller a colleague "
                        "will take care of it.")
