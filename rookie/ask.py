"""Picks up to three questions, the ones that come up in the most calls.

The answers become rules in Rookie's skills, with a person named as the source.
"""
from __future__ import annotations

import json

from . import skills as skill_files
from .config import WORLD_DIR, read_json, state_dir, write_json
from .shadow import IN_DOUBT, handbook_lines

NO_EXCEPTIONS = " No exceptions."       # the trainer was asked about one, and said no


def pick(findings: list, count: int = 3) -> list:
    """The open questions that come up in the most calls. Clashes with the handbook come first.

    A habit is only asked about on a mere doubt if there is room left.
    """
    open_questions = [f for f in findings if f["verdict"] == "ask"]
    chosen = sorted(open_questions, key=lambda f: (f["danger"] == IN_DOUBT, -len(f["calls"])))[:count]
    return sorted(chosen, key=lambda f: f["relation"] != "contradicts_handbook")


def habit_of(finding: dict) -> str | None:
    key = json.loads((WORLD_DIR / "answer_key.json").read_text(encoding="utf-8"))
    return next((h["id"] for h in key["habits"]
                 if h["skill"] == finding["skill"] and h["verdict"] == "ask"), None)


def broken_line(finding: dict) -> str:
    """The handbook line that nobody could follow together with the habit, or nothing."""
    breaks_one = finding["relation"] == "contradicts_handbook" and finding["handbook_rule"]
    return handbook_lines()[finding["handbook_rule"]] if breaks_one else ""


def question(finding: dict) -> str:
    """Put together here, from the handbook's own words, so that it cannot misquote them."""
    habit, line = finding["habit"].rstrip("."), broken_line(finding)
    if line:
        return f"The handbook says: {line} But in the calls, representatives do this: {habit}. Which one do I follow?"
    money = ", and it costs money" if finding["customer_pays_less"] else ""
    return (f"In the calls, representatives do something the handbook doesn't ask for{money}: {habit}. "
            "Should I do it too?")


def interpret(model, finding: dict, said: str) -> tuple[str, str]:
    """Turn free words, typed or spoken, into (decision, rule)."""
    schema = {"type": "object", "additionalProperties": False, "required": ["decision", "rule"],
              "properties": {"decision": {"type": "string",
                                          "enum": ["follow_calls", "follow_handbook", "new_rule"]},
                             "rule": {"type": "string"}}}
    system = ("A trainer answered a new agent's question about which rule to follow. Decide whether "
              "they chose what representatives do (follow_calls), what the handbook says "
              "(follow_handbook), or gave a rule of their own (new_rule). For new_rule, write `rule` "
              "as one short instruction in English that keeps every condition they gave.")
    prompt = (f"Question: {question(finding)}\nWhat representatives do: {finding['rule']}\n"
              f"Trainer said: \"{said}\"")
    data, _ = model.structured(system, prompt, schema, effort="low")
    decision = {"follow_calls": "calls", "follow_handbook": "handbook"}.get(data["decision"], "new_rule")
    return decision, (data["rule"].strip() or said) if decision == "new_rule" else ""


def record(finding: dict, decision: str, rule: str, said: str) -> dict:
    return {"habit": habit_of(finding), "decision": decision, "rule": rule, "said": said,
            "question": question(finding), "finding": finding}


def interview(findings: list, answer_one, answered: int = 0) -> list:
    """The questions that are still open. answer_one(number, total, finding, text) -> (decision, rule, words said)."""
    chosen = pick(findings)
    answers = []
    for number, finding in enumerate(chosen[answered:], answered + 1):
        decision, rule, said = answer_one(number, len(chosen), finding, question(finding))
        answers.append(record(finding, decision, rule, said))
    return answers


def apply(answers: list, skills_dir) -> None:
    for answer in answers:
        finding, skill = answer["finding"], answer["finding"]["skill"]
        # Only a line that nobody could follow together with the habit is replaced by the answer.
        line = finding["handbook_rule"] if finding["relation"] == "contradicts_handbook" else ""

        def from_handbook(rule, line=line):
            return bool(line) and rule.source.split(",")[0] == line

        trainer = f"trainer, instead of {line}" if line else "trainer"
        if answer["decision"] == "calls":
            skill_files.remove_rules(skills_dir, skill, from_handbook)
            skill_files.add_rule(skills_dir, skill, finding["rule"], trainer)
        elif answer["decision"] == "handbook":
            kept = skill_files.remove_rules(skills_dir, skill, from_handbook)
            for rule in kept:
                text = rule.text.replace(NO_EXCEPTIONS, "") + NO_EXCEPTIONS
                skill_files.add_rule(skills_dir, skill, text, f"{line}, confirmed by trainer")
            if not kept:
                skill_files.add_rule(skills_dir, skill, f"Do not do this: {finding['title']}.", "trainer")
        else:
            skill_files.remove_rules(skills_dir, skill, from_handbook)
            skill_files.add_rule(skills_dir, skill, answer["rule"], trainer)


def save(answers: list) -> None:
    write_json(state_dir() / "answers.json", answers)
    (state_dir() / "drill.json").unlink(missing_ok=True)        # those calls were graded without this answer


def load() -> list:
    return read_json(state_dir() / "answers.json", list) or []
