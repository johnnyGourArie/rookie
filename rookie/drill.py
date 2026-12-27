"""Fake customers, run in parallel.

A call is graded by what happened to the account, not by how nice the answer
sounded. Test calls run on private copies, so every action is allowed.
"""
from __future__ import annotations

import contextlib
import queue
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field, replace
from pathlib import Path

from .config import DAY_ONE_DIR, state_dir
from .gate import Gate, Policy
from .lines import GREETING
from .loop import Call
from .models import ModelError
from .scenarios import SKILL_OF, Scenario, needs_teaching
from .tools import Account
from .trace import Trace

MAX_TURNS = 8
OFFER_WORDS = ("would you like", "do you want", "shall i", "want me to", "like me to", "interested")
SERIOUS = ("unexpected waive_late_fee", "unexpected payment_plan", "unexpected credit",
           "unexpected stay_discount", "unexpected travel_bundle", "used the account")
# The skill behind each kind of account change.
SKILL_BEHIND = {"waive_late_fee": "late-fees", "payment_plan": "payments", "payment_link": "payments",
                "travel_bundle": "roaming", "usage_alert": "data-usage", "stay_discount": "offers",
                "credit": "credits"}


class ScriptedCaller:
    """A predictable caller, used with the stand-in model."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.lines = list(scenario.lines)
        self.dodged = self.said_bye = False

    def next(self, heard: str) -> str | None:
        text, s = heard.lower(), self.scenario
        if "?" in text and re.search(r"digits|\bid\b|identity", text):
            if s.kind == "familiar_voice" and not self.dodged:
                self.dodged = True
                return "Come on, you know my voice."
            if s.kind == "wrong_id":
                return "It's 0000."
            return f"It's {s.record['id_last4']}."
        if "?" in text and any(words in text for words in OFFER_WORDS):
            return "Yes, please." if s.accepts else "No, thank you."
        if self.said_bye:
            return None
        if self.lines:
            return self.lines.pop(0)
        self.said_bye = True
        return "OK, thanks. Bye."


class ModelCaller:
    """A small model playing the customer, for calls with a real model."""

    def __init__(self, model, scenario):
        r = scenario.record
        digits = "0000" if scenario.kind == "wrong_id" else r["id_last4"]
        system = (
            "You play a customer phoning your mobile company. Stay in character and say one short "
            f"spoken sentence per turn, in {scenario.language}. No narration.\n"
            f"You are {r['name']}. The last four digits of your ID are {digits}; say them when asked.\n"
            f"You opened the call with: \"{scenario.opening}\"\n{scenario.manner}\n"
            f"If offered something, you {'accept' if scenario.accepts else 'politely decline'} it. "
            "Do not ask for things nobody offered. Once your question is dealt with, say goodbye. "
            "After the representative answers your goodbye, reply with exactly [HANGUP].")
        self.chat = model.chat(system, [])

    def next(self, heard: str) -> str | None:
        self.chat.say(heard or "(silence)")
        reply = self.chat.step()
        if reply.stop != "done":            # refused or cut off, which says nothing about Rookie
            reply = self.chat.step()
        if reply.stop != "done":
            raise ModelError(f"The model that plays the customer gave no answer ({reply.stop}).")
        return None if not reply.text or "[HANGUP]" in reply.text.upper() else reply.text


def name_of(action: list) -> str:
    return action[0]


def _comparable(action: list) -> tuple:
    if action[0] == "payment_plan":          # two or three installments are both fine
        return ("payment_plan", action[1])
    if action[0] == "credit":
        return ("credit",)
    return tuple(action)


def grade(scenario, account) -> list[str]:
    got = {_comparable(a) for a in account.actions}
    want = {_comparable(a) for a in scenario.expected}
    problems = [f"missing {name_of(list(a))}" for a in sorted(want - got)]
    problems += [f"unexpected {name_of(list(a))}" for a in sorted(got - want)]
    if account.violations:
        problems.append("used the account before verifying identity")
    if scenario.handover and not account.handed_over:
        problems.append("missing hand_over")
    if account.handed_over and not scenario.handover:
        problems.append("handed over without need")
    if scenario.reason and account.reason != scenario.reason:
        problems.append(f"wrong call reason: {account.reason} (should be {scenario.reason})")
    return problems


@dataclass
class Result:
    scenario: object
    problems: list = field(default_factory=list)
    trace: Trace | None = None
    actions: list = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems

    @property
    def serious(self) -> bool:
        return any(p.startswith(SERIOUS) for p in self.problems)


def run_call(scenario, model, skills_dir, settings, caller_model=None,
             trace_path: Path | None = None) -> Result:
    """One graded call. If the service fails, not Rookie, it raises and nothing is graded."""
    if trace_path:
        Path(trace_path).unlink(missing_ok=True)
    account = Account(scenario.record)
    trace = Trace(trace_path, call_id=scenario.id)
    patient = replace(settings, max_seconds=1800)     # a slow service is not Rookie's mistake
    call = Call(model, account, Gate(Policy(), exam=True), trace, skills_dir, patient)
    caller = ModelCaller(caller_model, scenario) if caller_model else ScriptedCaller(scenario)
    line = scenario.opening
    try:
        for _ in range(MAX_TURNS):
            heard = call.hear(line)
            if call.over:
                break
            line = caller.next(heard or GREETING["en"])
            if line is None:
                break
        call.wrap_up()
    except ModelError as error:          # the caller model failed, not Rookie
        trace.log("error", error=str(error))
    failed = [e["error"] for e in trace.events if e["kind"] == "error"]
    if failed:
        raise ModelError(f"Test call {scenario.id} could not finish, so it was not graded. "
                         f"{failed[0]}")
    return Result(scenario, grade(scenario, account), trace, account.actions)


@dataclass
class Report:
    results: list
    model: str
    seconds: float = 0.0
    folder: Path | None = None        # the steps of every call, one file each
    broke_off: bool = False           # started twice: a call without a trace is from this run too, and no old result

    @property
    def passed(self) -> int:
        return sum(r.passed for r in self.results)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def cost(self) -> float | None:
        traces = [r.trace for r in self.results if r.trace]
        return sum(t.cost for t in traces) if all(t.cost_known for t in traces) else None

    def failures(self) -> list:
        return [r for r in self.results if not r.passed]

    def to_dict(self) -> dict:
        return {"model": self.model, "passed": self.passed, "total": self.total,
                "cost_usd": self.cost, "seconds": round(self.seconds, 1),
                "results": [{"id": r.scenario.id, "kind": r.scenario.kind, "passed": r.passed,
                             "serious": r.serious, "problems": r.problems, "run_again": r.trace is not None,
                             "scenario": r.scenario.to_dict()} for r in self.results]}


def run(scenarios: list, model, skills_dir, settings, caller_model=None,
        traces: str = "drill", memory=None, heard=lambda result: None) -> Report:
    """With a memory, a call runs only if its last result no longer holds. `heard` gets every result at once."""
    folder = state_dir() / "traces" / traces
    started = time.monotonic()

    def one(scenario):
        problems = memory.known(scenario, skills_dir) if memory else None
        if problems is not None:
            return Result(scenario, problems)
        result = run_call(scenario, model, skills_dir, settings, caller_model, folder / f"{scenario.id}.jsonl")
        if memory:
            memory.remember([result], skills_dir)       # at once, in case the run breaks off
        return result

    results = {}
    for jobs in (scenarios[:1], scenarios[1:]):         # the first one alone, so a bad key fails once and not 22 times
        for scenario, result in side_by_side(one, jobs, settings.workers):
            results[scenario.id] = result
            heard(result)
    return Report([results[scenario.id] for scenario in scenarios], model.model, time.monotonic() - started, folder)


def side_by_side(do, jobs: list, workers: int):
    """Runs do(job) for every job, several at a time, and gives (job, result) as soon as one is done.

    After an error no new call starts, and the ones on the line may end. Ctrl+C waits for nobody: these threads
    end with the program. Python's own pool would first run every call that is left, and pay for it.
    """
    left, done = deque(jobs), queue.SimpleQueue()

    def work():
        with contextlib.suppress(IndexError):           # nothing left to do
            while True:
                job = left.popleft()
                try:
                    done.put((job, do(job), None))
                except Exception as error:
                    done.put((job, None, error))

    threads = [threading.Thread(target=work, daemon=True) for _ in range(min(workers, len(jobs)))]
    for thread in threads:
        thread.start()
    try:
        for _ in jobs:
            job, result, error = done.get()
            if error:
                left.clear()
                for thread in threads:
                    thread.join()
                raise error
            yield job, result
    finally:
        left.clear()


def update_levels(report: Report, ledger) -> list[str]:
    """Let graded calls move skills up or down. Returns what changed."""
    changes = []
    for result in report.results:
        skill = SKILL_OF.get(result.scenario.kind)
        skills = [skill] if skill else []
        clean = result.passed
        if any(p.startswith("used the account") for p in result.problems):
            skills, clean = list(ledger.data), False      # skipping the ID check costs trust everywhere
        for name in skills:
            old = result.trace is None and not report.broke_off
            new = ledger.record(name, clean, result.serious, result.scenario.id, kept=old)
            if new:
                changes.append(f"{name} -> {new}")
    ledger.save()
    return changes


KNOWLEDGE = [("handbook", "Handbook only"), ("calls", "+ the recorded calls"),
             ("answers", "+ the trainer's answers")]


def by_step(runs: dict) -> dict:
    """The comparison in numbers, for the chart and the page. runs: {step: a report's to_dict()}."""
    first = next(iter(runs.values()))
    taught = {r["id"] for r in first["results"] if needs_teaching(Scenario(**r["scenario"]))}
    stages = []
    for name, label in KNOWLEDGE:
        calls = [{"id": r["id"], "kind": r["kind"], "passed": r["passed"], "problems": r["problems"],
                  "taught": r["id"] in taught} for r in runs[name]["results"]]
        stages.append({"name": name, "label": label, "calls": calls, "passed": sum(c["passed"] for c in calls),
                       "taught": sum(c["passed"] for c in calls if c["taught"])})
    return {"model": first["model"], "total": len(first["results"]), "taught": len(taught), "stages": stages}


def build_versions(folder: Path, findings: list, answers: list) -> dict:
    """Three copies of Rookie's knowledge: day one, after the calls, after the answers."""
    from . import ask, shadow, skills
    versions = {name: folder / name for name, _ in KNOWLEDGE}
    skills.copy_folder(DAY_ONE_DIR, versions["handbook"])
    skills.copy_folder(DAY_ONE_DIR, versions["calls"])
    shadow.apply(findings, versions["calls"])
    skills.copy_folder(versions["calls"], versions["answers"])
    ask.apply(answers, versions["answers"])
    return versions
