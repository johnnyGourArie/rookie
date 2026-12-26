"""What Rookie knows: one markdown file per skill, and every rule names its source.

    ---
    name: late-fees
    description: Late payment fees
    ---
    - Never cancel a late fee. [H-3.2]
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import Trouble, write_whole

RULE = re.compile(r"^- (.+?) \[([^\[\]]+)\]$")


@dataclass
class Rule:
    text: str
    source: str

    def line(self) -> str:
        return f"- {self.text} [{self.source}]"


@dataclass
class Skill:
    name: str
    description: str
    rules: list


def _one_line(text: str) -> str:
    """Keep a rule on one line, with square brackets reserved for its source."""
    return " ".join(str(text).split()).replace("[", "(").replace("]", ")")


def parse(text: str, file: str = "This file") -> Skill:
    """People edit these files too. A line that is no rule is said out loud, or Rookie would leave it out unseen."""
    _, front, body = (text.split("---", 2) + ["", ""])[:3]
    meta = {name.strip(): about.strip() for name, _, about in (line.partition(":") for line in front.splitlines())}
    if not (meta.get("name") and meta.get("description")):
        raise Trouble(f"{file} has to start with a name and a description, between two lines of three dashes.")
    rules = []
    for line in filter(None, map(str.strip, body.splitlines())):
        if not (rule := RULE.match(line)):
            raise Trouble(f"{file} has a line that is not a rule with its source: “{line}”. "
                          "This is how one looks:  - Never cancel a late fee. [H-3.2]")
        rules.append(Rule(*rule.groups()))
    return Skill(meta["name"], meta["description"], rules)


def render(skill: Skill) -> str:
    lines = "".join(rule.line() + "\n" for rule in skill.rules)
    return f"---\nname: {skill.name}\ndescription: {skill.description}\n---\n{lines}"


def load_all(folder: Path) -> dict[str, Skill]:
    found = [parse(p.read_text(encoding="utf-8"), str(p)) for p in sorted(Path(folder).glob("*.md"))]
    return {skill.name: skill for skill in found}


def _save(folder: Path, skill: Skill) -> None:
    write_whole(Path(folder) / f"{skill.name}.md", render(skill))


def add_rule(folder: Path, name: str, text: str, source: str) -> None:
    skill = load_all(folder)[name]
    text = _one_line(text)
    if text and not any(rule.text == text for rule in skill.rules):
        skill.rules.append(Rule(text, _one_line(source)))
        _save(folder, skill)


def remove_rules(folder: Path, name: str, matches) -> list[Rule]:
    skill = load_all(folder)[name]
    removed = [rule for rule in skill.rules if matches(rule)]
    if removed:
        skill.rules = [rule for rule in skill.rules if not matches(rule)]
        _save(folder, skill)
    return removed


def copy_folder(source: Path, target: Path) -> None:
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob("*.md"):
        old.unlink()
    for path in Path(source).glob("*.md"):
        shutil.copy(path, target / path.name)
