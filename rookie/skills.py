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


def parse(text: str) -> Skill:
    _, front, body = text.split("---", 2)
    meta = dict(line.split(":", 1) for line in front.strip().splitlines())
    rules = [Rule(*m.groups()) for line in body.splitlines() if (m := RULE.match(line.strip()))]
    return Skill(meta["name"].strip(), meta["description"].strip(), rules)


def render(skill: Skill) -> str:
    lines = "".join(rule.line() + "\n" for rule in skill.rules)
    return f"---\nname: {skill.name}\ndescription: {skill.description}\n---\n{lines}"


def load_all(folder: Path) -> dict[str, Skill]:
    found = [parse(p.read_text(encoding="utf-8")) for p in sorted(Path(folder).glob("*.md"))]
    return {skill.name: skill for skill in found}


def _save(folder: Path, skill: Skill) -> None:
    (Path(folder) / f"{skill.name}.md").write_text(render(skill), encoding="utf-8")


def add_rule(folder: Path, name: str, text: str, source: str) -> None:
    skill = load_all(folder)[name]
    text = _one_line(text)
    if not any(rule.text == text for rule in skill.rules):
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
