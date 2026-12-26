"""The same test calls on two models, with the same skills and the same callers.

It answers one question: if we change the model in the settings, what breaks?
"""
from __future__ import annotations

from math import comb
from statistics import median

from .trace import read
from .words import KINDS, problem


def steps(report) -> list[list[dict]]:
    """What happened in each call. One that ran before the swap broke off has left it in its file."""
    found = []
    for result in report.results:
        file = None if result.trace else report.folder / f"{result.scenario.id}.jsonl"
        if result.trace or file.exists():
            found.append(result.trace.events if result.trace else read(file))
    return found


def waits(report) -> list[float]:
    """Seconds from the end of each thing the caller said to Rookie's first words."""
    found = []
    for events in steps(report):
        waited = None
        for event in events:
            if event["kind"] == "caller":
                waited = 0.0
            elif event["kind"] == "model" and waited is not None:
                waited += event["seconds"]
            elif event["kind"] == "rookie" and waited is not None:
                found.append(waited)
                waited = None
    return found


def cost(report) -> str:
    """Of one call, on average."""
    calls = steps(report)
    costs = [event["cost_usd"] for events in calls for event in events if event["kind"] == "model"]
    return "not priced" if None in costs else f"${sum(costs) / max(1, len(calls)):.3f}"


def luck(a: int, b: int) -> float:
    """How often a coin would split a + b calls at least this unevenly."""
    n = a + b
    return min(1.0, sum(comb(n, k) for k in range(max(a, b), n + 1)) / 2 ** (n - 1)) if n else 1.0


def verdict(ours: list, theirs: list) -> str:
    n = len(ours) + len(theirs)
    if not n:
        return "They agree on every call."
    chance = luck(len(ours), len(theirs))
    says = ("so this does not show that one is better" if chance > 0.05
            else "so the difference is probably real")
    return (f"They differ on {n} call{'s' * (n > 1)}, {max(len(ours), len(theirs))} to "
            f"{min(len(ours), len(theirs))}. A coin would do that {max(chance, 0.01):.0%} of the time"
            f"{' or less' if chance < 0.01 else ''}, {says}.")


def rows(ours, theirs) -> list[list[str]]:
    """Two reports side by side."""
    both = (ours, theirs)
    return [
        ["", *(r.model for r in both)],
        ["test calls that went right", *(f"{r.passed} of {r.total}" for r in both)],
        ["calls with a serious mistake", *(str(sum(x.serious for x in r.results)) for r in both)],
        ["cost of a call", *(cost(r) for r in both)],
        ["typical wait for an answer", *(f"{median(waits(r) or [0]):.1f} s" for r in both)],
    ]


def difference(ours, theirs) -> list[str]:
    """Where they differ: the verdict first, then the calls that only one of them got right."""
    only = {0: [], 1: []}
    for pair in zip(ours.results, theirs.results):
        if pair[0].passed != pair[1].passed:
            only[int(pair[1].passed)].append(pair)
    lines = [verdict(only[0], only[1])]
    for side, pairs in only.items():
        if pairs:
            lines += ["", f"Only {(ours, theirs)[side].model} got these right:", ""]
        for pair in pairs:
            failed = pair[1 - side]
            kind = KINDS.get(failed.scenario.kind, "A real call")
            problems = "; ".join(problem(found) for found in failed.problems)
            lines.append(f"- {kind} ({failed.scenario.id}). About the other one: {problems}")
    return lines


def markdown(ours, theirs) -> str:
    head, *body = rows(ours, theirs)
    table = ["| " + " | ".join(row) + " |" for row in (head, ["---"] * 3, *body)]
    return "\n".join([*table, "", *difference(ours, theirs)])
