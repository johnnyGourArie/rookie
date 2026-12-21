"""What a change made by Rookie may contain. CI runs this file from the main branch,
so a branch cannot loosen its own check.

    python rookie/guard.py BASE HEAD

Allowed: edits to the rules inside existing skill files, new regression tests and
the saved model answers for them. Nothing else: not grading, not the permission
check, not an existing test. Standard library only.
"""
from __future__ import annotations

import re
import subprocess
import sys

SKILL = re.compile(r"skills/[a-z0-9-]+\.md")
TEST = re.compile(r"tests/regressions/R\d+\.json")
ANSWERS = "tests/saved_answers.jsonl"
RULE = re.compile(r"- .+ \[[^\[\]]+\]")


def _git(root, *args) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def _header(text: str) -> str:
    return text.split("---", 2)[1] if text.count("---") >= 2 else ""


def check(base: str, head: str, root=".") -> list[str]:
    """Returns what is wrong with the change from base to head. Empty means allowed."""
    base = _git(root, "merge-base", base, head).strip()
    problems = []
    for line in _git(root, "diff", "--name-status", "--no-renames", base, head).splitlines():
        status, path = line.split("\t", 1)
        if SKILL.fullmatch(path):
            if status != "M":
                problems.append(f"{path}: skills can be edited, not added or removed")
                continue
            before, after = _git(root, "show", f"{base}:{path}"), _git(root, "show", f"{head}:{path}")
            if _header(before) != _header(after):
                problems.append(f"{path}: the name or description changed")
            body = after.split("---", 2)[-1].strip().splitlines()
            if not all(RULE.fullmatch(rule) for rule in body):
                problems.append(f"{path}: every line must be a rule that names its source")
        elif TEST.fullmatch(path):
            if status != "A":
                problems.append(f"{path}: an existing test was changed or removed")
        elif path != ANSWERS:
            problems.append(f"{path}: Rookie may not change this file")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python rookie/guard.py BASE HEAD")
    found = check(sys.argv[1], sys.argv[2])
    for problem in found:
        print(f"guard: {problem}")
    raise SystemExit(1 if found else 0)
