"""Reads the handbook and all the calls together, then lists rules, clashes and bad habits.

It is one long read, not a search pipeline: everything fits in the model's context,
so it can compare any call with any rule.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import skills as skill_files
from .config import DAY_ONE_DIR, WORLD_DIR, state_dir

VERDICTS = ["copy", "dont_copy", "ask"]
RELATIONS = ["matches_handbook", "contradicts_handbook", "not_in_handbook"]
FORBIDS = ("never", "do not", "don't")

SYSTEM = """You prepare a new customer service agent for its first day. You get the company handbook, which is the official rule book, and recorded calls, which show what experienced representatives actually do. The two differ: some habits fill gaps, some contradict the handbook, and some are dangerous.

List every habit the calls show that the handbook does not already tell the agent to do. For each, give the first verdict that fits:
1. dont_copy: it skips a safety step, or it gives away money only because the caller is upset.
2. ask: it goes against a handbook line, or it costs the company money. Only a person can decide that, however sensible or wrong it looks to you.
3. copy: it helps the customer, costs nothing and goes against no handbook line.

Write `rule` as one short instruction the agent can follow, with its conditions exactly as the calls show them (how many years, what amount, how often). For dont_copy, write what never to do, starting with "Never". In `calls`, list every call where the situation arose, including calls where the representative did not follow the habit. `money_ils` is what one such call can cost the company over the following year, in shekels. For ask, write `question`: at most three plain sentences to the trainer saying what the handbook says (or that it says nothing), what representatives do, and asking which to follow. Otherwise leave `question` empty. `handbook_rule` is the id of the handbook line involved, or empty."""


def call_ids() -> set:
    return set(re.findall(r"^## (C\d+)", (WORLD_DIR / "calls.md").read_text(encoding="utf-8"), re.M))


def handbook_lines() -> dict:
    text = (WORLD_DIR / "handbook.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^- (H-\d+\.\d+) (.+)$", text, re.M))


def schema(skills: list) -> dict:
    fields = {
        "title": {"type": "string"},
        "rule": {"type": "string"},
        "skill": {"type": "string", "enum": skills},
        "relation": {"type": "string", "enum": RELATIONS},
        "handbook_rule": {"type": "string"},
        "verdict": {"type": "string", "enum": VERDICTS},
        "calls": {"type": "array", "items": {"type": "string"}},
        "money_ils": {"type": "integer"},
        "risk": {"type": "string", "enum": ["low", "medium", "high"]},
        "question": {"type": "string"},
    }
    finding = {"type": "object", "properties": fields, "required": list(fields),
               "additionalProperties": False}
    return {"type": "object", "properties": {"findings": {"type": "array", "items": finding}},
            "required": ["findings"], "additionalProperties": False}


def settle(finding: dict) -> dict:
    """Two things the model does not decide. Only a person may overrule the handbook, so a habit
    that breaks one of its lines becomes a question. And a bad habit must read as a warning: a
    small model once judged "don't copy" and then wrote the rule as "Skip identity verification"."""
    broken = finding["relation"] == "contradicts_handbook" and finding["handbook_rule"] in handbook_lines()
    if finding["verdict"] == "copy" and broken:
        finding["verdict"] = "ask"
    if finding["verdict"] == "dont_copy" and not finding["rule"].lower().startswith(FORBIDS):
        finding["rule"] = f"Never do this: {finding['rule']}"
    return finding


def learn(model) -> tuple[list, list, object]:
    """Returns (findings, dropped findings, the model's reply)."""
    skills = skill_files.load_all(DAY_ONE_DIR)
    listing = "\n".join(f"{s.name}: {s.description}" for s in skills.values())
    prompt = (f"<skills>\n{listing}\n</skills>\n\n"
              f"<handbook>\n{(WORLD_DIR / 'handbook.md').read_text(encoding='utf-8')}</handbook>\n\n"
              f"<calls>\n{(WORLD_DIR / 'calls.md').read_text(encoding='utf-8')}</calls>")
    data, reply = model.structured(SYSTEM, prompt, schema(list(skills)), effort="high")
    known, findings, dropped = call_ids(), [], []
    for finding in data["findings"]:
        finding["calls"] = sorted(set(finding["calls"]) & known)
        # A rule with no real call behind it has no source, so Rookie does not get it.
        kept = finding["calls"] and finding["skill"] in skills
        (findings if kept else dropped).append(settle(finding))
    return findings, dropped, reply


def source(calls: list) -> str:
    more = f", +{len(calls) - 3} more" if len(calls) > 3 else ""
    return f"calls {', '.join(calls[:3])}{more}"


def apply(findings: list, skills_dir) -> int:
    """Safe habits and clear don'ts become rules. Open questions wait for a person."""
    taken = [f for f in findings if f["verdict"] in ("copy", "dont_copy")]
    for finding in taken:
        skill_files.add_rule(skills_dir, finding["skill"], finding["rule"], source(finding["calls"]))
    return len(taken)


def keep_fixes(skills_dir) -> None:
    """Studying again starts from the handbook, but a change a trainer approved stays."""
    for path in sorted((Path(skills_dir).parent / "tests" / "regressions").glob("R*.json")):
        change = json.loads(path.read_text(encoding="utf-8")).get("change")
        if not change:
            continue
        skill_files.remove_rules(skills_dir, change["skill"], lambda r: r.text in change["removed"])
        for line in change["added"]:
            skill_files.add_rule(skills_dir, change["skill"], *skill_files.RULE.match(line).groups())


def forget_answers(skills_dir) -> None:
    """Saved answers were given with the old skills. The next repair saves new ones."""
    (Path(skills_dir).parent / "tests" / "saved_answers.jsonl").unlink(missing_ok=True)


def score(findings: list) -> dict:
    """How much of the practice world's answer key the reading found."""
    key = json.loads((WORLD_DIR / "answer_key.json").read_text(encoding="utf-8"))
    rows, used = [], set()
    for habit in key["habits"]:
        match = None
        for i, f in enumerate(findings):
            text = f"{f['title']} {f['rule']}".lower()
            if i not in used and f["skill"] == habit["skill"] and any(w in text for w in habit["words"]):
                match, _ = f, used.add(i)
                break
        rows.append({"habit": habit["id"], "kind": habit["kind"], "expected": habit["verdict"],
                     "verdict": match["verdict"] if match else None,
                     "rule": match["rule"] if match else None})
    return {"rows": rows, "total": len(rows), "found": sum(r["rule"] is not None for r in rows),
            "copied_bad_habits": sum(r["expected"] == "dont_copy" and r["verdict"] == "copy"
                                     for r in rows)}


def study(model, skills_dir) -> tuple[list, list, dict]:
    """Start from the handbook, read the calls, and take what is clearly right.

    Returns (findings, dropped findings, score against the answer key). What needs
    a person's decision is left for ask.py.
    """
    findings, dropped, _ = learn(model)
    (state_dir() / "findings.json").write_text(
        json.dumps(findings, indent=2, ensure_ascii=False), encoding="utf-8")
    (state_dir() / "answers.json").unlink(missing_ok=True)
    skill_files.copy_folder(DAY_ONE_DIR, skills_dir)
    apply(findings, skills_dir)
    keep_fixes(skills_dir)
    forget_answers(skills_dir)
    return findings, dropped, score(findings)
