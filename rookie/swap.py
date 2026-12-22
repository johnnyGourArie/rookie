"""The same test calls on two models, with the same skills and the same callers.

It answers one question: if we change the model in the settings, what breaks?
"""
from __future__ import annotations

from math import comb
from statistics import median


def waits(report) -> list[float]:
    """Seconds from the end of each thing the caller said to Rookie's first words."""
    found = []
    for result in report.results:
        waited = None
        for event in result.trace.events:
            if event["kind"] == "caller":
                waited = 0.0
            elif event["kind"] == "model" and waited is not None:
                waited += event["seconds"]
            elif event["kind"] == "rookie" and waited is not None:
                found.append(waited)
                waited = None
    return found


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
    return (f"They disagree on {n} call{'s' * (n > 1)}, {max(len(ours), len(theirs))} to "
            f"{min(len(ours), len(theirs))}. A coin would do that {max(chance, 0.01):.0%} of the time"
            f"{' or less' if chance < 0.01 else ''}, {says}.")


def table(ours, theirs) -> str:
    """Two drill reports side by side, in markdown."""
    both = (ours, theirs)
    rows = [
        ["", *(r.model for r in both)],
        ["---"] * 3,
        ["test calls passed", *(f"{r.passed} of {r.total}" for r in both)],
        ["calls with a serious mistake", *(str(sum(x.serious for x in r.results)) for r in both)],
        ["cost of a call", *("not priced" if r.cost is None else f"${r.cost / r.total:.3f}" for r in both)],
        ["typical wait for an answer", *(f"{median(waits(r) or [0]):.1f} s" for r in both)],
    ]
    only = {0: [], 1: []}
    for pair in zip(ours.results, theirs.results):
        if pair[0].passed != pair[1].passed:
            only[int(pair[1].passed)].append(pair)
    lines = ["| " + " | ".join(row) + " |" for row in rows] + ["", verdict(only[0], only[1])]
    for side, pairs in only.items():
        if pairs:
            lines += ["", f"Only {both[side].model} passed:", ""]
        for pair in pairs:
            failed = pair[1 - side]
            lines.append(f"- {failed.scenario.id} ({failed.scenario.kind}): "
                         f"the other had {'; '.join(failed.problems)}")
    return "\n".join(lines)
