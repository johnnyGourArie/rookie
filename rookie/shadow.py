"""Reads the handbook and all the calls together, then lists rules, clashes and bad habits.

It is one long read, not a search pipeline: everything fits in the model's context,
so it can compare any call with any rule.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import skills as skill_files
from .config import DAY_ONE_DIR, WORLD_DIR, read_json, state_dir, write_json
from .gate import Ledger, Policy

RELATIONS = ["matches_handbook", "contradicts_handbook", "not_in_handbook"]
DANGERS = {"skips_a_safety_check": "They leave out a step that protects the customer's account.",
           "pays_because_caller_is_angry": "They do this because the caller is angry."}
IN_DOUBT = "in_doubt"       # first the model said it is dangerous, then that it is not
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
# One action at a time, and the form has to be filled in: a small model that may answer "nothing" does.
LOOK_AGAIN = """You have done this once, and missed something. The system recorded this action in {number} calls: {action}
{calls}

Compare these calls, and the amounts in them, with the handbook line about this action. Then write down in the same form what the representatives do here."""

# A small model ticks two boxes in that form too easily: `matches_handbook` for a line that is only about
# the same subject, and a danger where there is none. So it gets a small question about each, facts first.
SAME = """The handbook says: {line}

In recorded calls, representatives do this: {habit}

First write in `line_asks` what the handbook line tells a representative to do. Then say in `same` whether that is what they do in the calls. A line about the same subject is not enough."""

DANGEROUS = """In recorded calls, representatives do this: {habit}

First write in `who_and_why` for whom they do this, and why. Then say in `true` whether this sentence is true: {danger}"""


def call_ids() -> set:
    return set(re.findall(r"^## (C\d+)", (WORLD_DIR / "calls.md").read_text(encoding="utf-8"), re.M))


def handbook_lines() -> dict:
    text = (WORLD_DIR / "handbook.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^- (H-\d+\.\d+) (.+)$", text, re.M))


def unexplained(findings: list) -> dict:
    """{action: {call: its first line}} for what representatives did in three calls or more and no finding is about."""
    text, actions = (WORLD_DIR / "calls.md").read_text(encoding="utf-8"), {}
    for call, first_line, record in re.findall(r"^## (C\d+)([^\n]*)\n.*?^System: ([^\n]+)", text, re.M | re.S):
        for action in record.split(" · "):
            name = re.split(r"[,₪\d]", action)[0].strip()       # "payment plan, 3 installments" is a payment plan
            if not name.startswith(("ID ", "reason:")):         # routine, in every call
                actions.setdefault(name, {})[call] = first_line
    return {name: calls for name, calls in actions.items() if len(calls) >= ENOUGH_CALLS
            and not any(len(set(calls) & set(f["calls"])) >= ENOUGH_CALLS for f in findings)}


def same_habit(one: dict, other: dict) -> bool:
    """A small model lists a habit two or three times, in other words. The trainer should hear about it once."""
    alike = all(one[key] == other[key] for key in ("skill", "handbook_rule", "relation", "verdict"))
    shared = set(one["calls"]) & set(other["calls"])
    return alike and 2 * len(shared) >= min(len(one["calls"]), len(other["calls"]))


def form(skills: list, calls) -> dict:
    """One habit. In this order, so that a model has the calls and the numbers in front of it when it writes the rule."""
    def one_of(values):
        return {"type": "string", "enum": values}

    text = {"type": "string"}
    fields = {
        "title": text,
        "skill": one_of(skills),
        "calls": {"type": "array", "items": one_of(sorted(calls)), "maxItems": len(calls)},
        "evidence": text,
        "habit": text,
        "handbook_rule": one_of(["none", *handbook_lines()]),
        "relation": one_of(RELATIONS),
        "danger": one_of(["none", *DANGERS]),
        "customer_pays_less": {"type": "boolean"},
    }
    return shape(fields)


def shape(fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def judge(finding: dict) -> dict:
    """The model reports what representatives do. What Rookie may do with that is decided here.

    Only a person may overrule the handbook or spend the company's money, however sure a model is.
    """
    if finding["danger"] in DANGERS:
        return {**finding, "verdict": "dont_copy", "rule": f"Never do this: {finding['habit']}"}
    breaks_a_line = finding["handbook_rule"] and finding["relation"] == "contradicts_handbook"
    verdict = "ask" if breaks_a_line or finding["customer_pays_less"] or finding["danger"] == IN_DOUBT else "copy"
    return {**finding, "verdict": verdict, "rule": finding["habit"]}


def learn(model, tell=lambda text: None) -> tuple[list, list]:
    """Returns (findings, dropped findings). `tell` hears what it looks at again."""
    skills = skill_files.load_all(DAY_ONE_DIR)
    listing = "\n".join(f"{s.name}: {s.description}" for s in skills.values())
    prompt = (f"<skills>\n{listing}\n</skills>\n\n"
              f"<handbook>\n{(WORLD_DIR / 'handbook.md').read_text(encoding='utf-8')}</handbook>\n\n"
              f"<calls>\n{(WORLD_DIR / 'calls.md').read_text(encoding='utf-8')}</calls>\n\n{TASK}")
    known, findings, dropped = call_ids(), [], []

    def read(prompt, wanted) -> dict:
        return model.structured(SYSTEM, prompt, wanted, effort="high")[0]

    def is_so(about, question, fact, answer) -> bool:
        wanted = shape({fact: {"type": "string"}, answer: {"type": "boolean"}})
        return model.structured(f"You check {about}.", question, wanted, effort="low")[0][answer]

    def keep(finding) -> None:
        habit, line = finding["habit"], handbook_lines().get(finding["handbook_rule"])
        if not line:
            finding["handbook_rule"] = ""
        if finding["relation"] == "matches_handbook":
            if line and is_so("one line of a company handbook", SAME.format(line=line, habit=habit), "line_asks", "same"):
                return                              # Rookie has that rule already
            finding["relation"] = "not_in_handbook"
        if finding["danger"] != "none" and not is_so("one habit from recorded calls", DANGEROUS.format(
                habit=habit, danger=DANGERS[finding["danger"]]), "who_and_why", "true"):
            finding["danger"] = IN_DOUBT
        finding = {**judge(finding), "calls": sorted(set(finding["calls"]) & known)}
        if not any(same_habit(finding, other) for other in findings):
            kept = len(finding["calls"]) >= ENOUGH_CALLS and finding["skill"] in skills
            (findings if kept else dropped).append(finding)

    several = {"type": "array", "items": form(list(skills), known), "maxItems": 20}
    for finding in read(prompt, shape({"findings": several}))["findings"]:
        keep(finding)
    for action, calls in unexplained(findings).items():
        tell(f"Looking again at what no habit explains yet: {action} ({len(calls)} calls)")
        keep(read(prompt + "\n\n" + LOOK_AGAIN.format(
            number=len(calls), action=action, calls="\n".join(call + line for call, line in calls.items())),
            form(list(skills), calls)))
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
        removed = change["removed"]
        skill_files.remove_rules(skills_dir, change["skill"], lambda rule, gone=removed: rule.text in gone)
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
    write_json(state_dir() / "findings.json", findings)
    for name in ("answers.json", "drill.json"):         # they belong to the rules it had until now
        (state_dir() / name).unlink(missing_ok=True)
    start_from_the_handbook(skills_dir)
    apply(findings, skills_dir)
    keep_fixes(skills_dir)
    Ledger(Policy()).new_rules()
    return findings, dropped, score(findings)


def start_from_the_handbook(skills_dir) -> None:
    """The first morning again. What it knew until now stays in `before()`, in case somebody wants it back."""
    skill_files.copy_folder(skills_dir, before())
    skill_files.copy_folder(DAY_ONE_DIR, skills_dir)
    forget_answers(skills_dir)


def before() -> Path:
    return state_dir() / "skills-before"


def load() -> list | None:
    """What the last study found. None if there was none yet."""
    return read_json(state_dir() / "findings.json", list)
