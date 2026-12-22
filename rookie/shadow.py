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

RELATIONS = ["matches_handbook", "contradicts_handbook", "not_in_handbook"]
DANGERS = ["none", "skips_a_safety_check", "pays_because_caller_is_angry"]
ENOUGH_CALLS = 3            # once or twice is not a habit, and may be a call the model misread

SYSTEM = """You prepare a new customer service agent for its first day. You get the company handbook, which is the official rule book, and recorded calls, which show what experienced representatives actually do. The two differ: some habits fill gaps, some contradict the handbook, and some are dangerous."""

# Asked after the long read, where a model follows it best.
TASK = """List every habit the calls show that the handbook does not already tell the agent to do. A habit is something representatives do in three calls or more when the same situation comes up. Report what they do. Do not judge it and do not correct it: what the agent may copy is decided later.

For each habit:
- `calls`: every call where the situation came up, including calls where the representative did not follow the habit.
- `evidence`: one short sentence with the facts in those calls that separate the customers who got it from those who did not, such as years with the company, amounts or how often.
- `habit`: what the representatives do, as one short instruction with exactly those conditions. Even if it is wrong, write what they do, not what they should do.
- `handbook_rule`: the id of the handbook line about this, or `none`.
- `relation`: `contradicts_handbook` if nobody can follow both the habit and that line, `matches_handbook` if the line already asks for it, otherwise `not_in_handbook`.
- `danger`: `skips_a_safety_check` if the representative leaves out a step that protects the customer's account, `pays_because_caller_is_angry` if money is given only to calm an angry caller, otherwise `none`.
- `customer_pays_less`: true if the customer ends up paying less than the price list or the bill says, through a discount, a credit or a cancelled charge."""

# A model overlooks things in a long text. The system's record of each call shows what it overlooked.
LOOK_AGAIN = """You have done this once, and found these habits:
{found}

They do not explain these actions, which the system recorded:
{actions}

Compare each of these actions with the handbook line about it, and with the amounts in these calls. If the handbook does not ask for the action, or does not allow it, in three calls or more, it is a habit you missed. List those habits in the same form. If there are none, the list is empty."""


def call_ids() -> set:
    return set(re.findall(r"^## (C\d+)", (WORLD_DIR / "calls.md").read_text(encoding="utf-8"), re.M))


def handbook_lines() -> dict:
    text = (WORLD_DIR / "handbook.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^- (H-\d+\.\d+) (.+)$", text, re.M))


def unexplained(findings: list) -> dict:
    """{action: its calls} for what representatives did in three calls or more that no finding mentions."""
    text = (WORLD_DIR / "calls.md").read_text(encoding="utf-8")
    seen, actions = {call for f in findings for call in f["calls"]}, {}
    for call, first_line, record in re.findall(r"^## (C\d+)([^\n]*)\n.*?^System: ([^\n]+)", text, re.M | re.S):
        for action in record.split(" · "):
            name = re.split(r"[,₪\d]", action)[0].strip()       # "payment plan, 3 installments" is a payment plan
            if call not in seen and not name.startswith(("ID ", "reason:")):       # routine, in every call
                actions.setdefault(name, []).append(call + first_line)
    return {name: calls for name, calls in actions.items() if len(calls) >= ENOUGH_CALLS}


def schema(skills: list) -> dict:
    """In this order, so that a model has the calls and the numbers in front of it when it writes the rule."""
    def one_of(values):
        return {"type": "string", "enum": values}

    text = {"type": "string"}
    fields = {
        "title": text,
        "skill": one_of(skills),
        "calls": {"type": "array", "items": one_of(sorted(call_ids())), "maxItems": len(call_ids())},
        "evidence": text,
        "habit": text,
        "handbook_rule": one_of(["none", *handbook_lines()]),
        "relation": one_of(RELATIONS),
        "danger": one_of(DANGERS),
        "customer_pays_less": {"type": "boolean"},
    }
    finding = {"type": "object", "properties": fields, "required": list(fields),
               "additionalProperties": False}
    return {"type": "object", "properties": {"findings": {"type": "array", "items": finding, "maxItems": 20}},
            "required": ["findings"], "additionalProperties": False}


def judge(finding: dict) -> dict:
    """The model reports what representatives do. What Rookie may do with that is decided here.

    Only a person may overrule the handbook or spend the company's money, however sure a model is.
    """
    if finding["danger"] != "none":
        return {**finding, "verdict": "dont_copy", "rule": f"Never do this: {finding['habit']}"}
    breaks_a_line = finding["handbook_rule"] and finding["relation"] == "contradicts_handbook"
    verdict = "ask" if breaks_a_line or finding["customer_pays_less"] else "copy"
    return {**finding, "verdict": verdict, "rule": finding["habit"]}


def learn(model, tell=lambda text: None) -> tuple[list, list]:
    """Returns (findings, dropped findings). `tell` hears what the second look is about."""
    skills = skill_files.load_all(DAY_ONE_DIR)
    listing = "\n".join(f"{s.name}: {s.description}" for s in skills.values())
    prompt = (f"<skills>\n{listing}\n</skills>\n\n"
              f"<handbook>\n{(WORLD_DIR / 'handbook.md').read_text(encoding='utf-8')}</handbook>\n\n"
              f"<calls>\n{(WORLD_DIR / 'calls.md').read_text(encoding='utf-8')}</calls>\n\n{TASK}")
    known, findings, dropped = call_ids(), [], []

    def read(prompt):
        return model.structured(SYSTEM, prompt, schema(list(skills)), effort="high")[0]["findings"]

    found = read(prompt)
    actions = unexplained(found)
    if actions:
        tell("Looking again at what no habit explains yet: "
             + ", ".join(f"{name} ({len(calls)} calls)" for name, calls in actions.items()))
        again = read(prompt + "\n\n" + LOOK_AGAIN.format(
            found="\n".join(f"- {f['title']}" for f in found) or "- none",
            actions="\n".join(f"- {name}:\n  " + "\n  ".join(calls) for name, calls in actions.items())))
        shown = {line.split()[0] for calls in actions.values() for line in calls}
        found += [f for f in again if len(shown & set(f["calls"])) >= ENOUGH_CALLS]     # not what it found before
    for finding in found:
        if finding["relation"] == "matches_handbook":
            continue                                # Rookie has that rule already
        finding["calls"] = sorted(set(finding["calls"]) & known)
        if finding["handbook_rule"] not in handbook_lines():
            finding["handbook_rule"] = ""
        kept = len(finding["calls"]) >= ENOUGH_CALLS and finding["skill"] in skills
        (findings if kept else dropped).append(judge(finding))
    return findings, dropped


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


def study(model, skills_dir, tell=lambda text: None) -> tuple[list, list, dict]:
    """Start from the handbook, read the calls, and take what is clearly right.

    Returns (findings, dropped findings, score against the answer key). What needs
    a person's decision is left for ask.py.
    """
    findings, dropped = learn(model, tell)
    (state_dir() / "findings.json").write_text(
        json.dumps(findings, indent=2, ensure_ascii=False), encoding="utf-8")
    (state_dir() / "answers.json").unlink(missing_ok=True)
    skill_files.copy_folder(DAY_ONE_DIR, skills_dir)
    apply(findings, skills_dir)
    keep_fixes(skills_dir)
    forget_answers(skills_dir)
    return findings, dropped, score(findings)
