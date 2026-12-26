"""Turns a failed call into a test, changes one skill, and proves the change by
running that call again, and every test call the change could affect.

It works on a copy. rookie/pulls.py asks a person before anything is kept.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace

from . import drill, trace
from . import skills as skill_files
from .config import HEBREW, ROOT, WORLD_DIR, Trouble, read_json, state_dir, write_json
from .gate import Ledger, Policy
from .memory import Memory
from .models import ModelError, SavedModel
from .scenarios import Scenario, overrule, regressions, suite
from .tools import REASONS, customers

MAX_NEW_RULES = 3
ON_A_BILL = ("waive_late_fee", "payment_plan", "payment_link")
# The tool behind each kind of account change.
TOOL_FOR = {"waive_late_fee": "waive_late_fee", "payment_plan": "create_payment_plan",
            "payment_link": "send_payment_link", "travel_bundle": "add_travel_bundle",
            "usage_alert": "turn_on_usage_alert", "stay_discount": "apply_stay_discount",
            "credit": "give_credit"}

SYSTEM = """You repair the skill files of Rookie, a phone agent at Hoopoe Telecom. A call went wrong. Change exactly one skill so that calls like this go right, without changing what happens on other calls.

Start with `why`: one sentence on what went wrong and what has to change. In `remove_rules`, put the rules that caused the mistake, and only those. In `add_rules`, write at most three short instructions. A rule has to work for any customer, so never mention a name, a number that identifies someone, or a test. State conditions exactly: how long, how much, how often. Never weaken the identity check."""

REVISE = """You are Rookie, a phone agent in training. You wanted to change your own instructions. Your trainer read every line of that change and said no. Do exactly what the trainer says, and nothing else.

Start with `why`: one sentence on what the trainer wants. In `leave_out`, put the numbers of the lines you added that have to go again. In `add_rules`, write a short instruction only if the trainer asks for something that no line says yet, or wants a line back that you took out. A list can stay empty."""


class FixError(Trouble):
    pass


@dataclass
class Case:
    scenario: Scenario          # its id is R001, R002, ...
    problems: list
    transcript: list
    origin: str                 # where the mistake was seen
    note: str = ""              # what the trainer said about it
    failed_at: float = field(default_factory=time.time)
    tried: list = field(default_factory=list)       # changes that did not make it, and why
    changed_mind: bool = False  # the trainer had answered otherwise before

    def to_test(self) -> dict:
        return {"id": self.scenario.id, "added": time.strftime("%Y-%m-%d"), "from": self.origin,
                "problems": self.problems, "note": self.note, "call": self.transcript,
                "scenario": self.scenario.to_dict()}


# ------------------------------------------------------------- the failed call

def transcript(events: list, tools: bool = True) -> list[str]:
    lines = []
    for e in events:
        if e["kind"] == "caller":
            lines.append(f"Caller: {e['text']}")
        elif e["kind"] == "rookie":
            lines.append(f"Rookie: {e['text']}")
        elif tools and e["kind"] == "tool":
            lines.append(f"(called {e['name']} {json.dumps(e['args'], ensure_ascii=False)})")
        elif tools and e["kind"] == "result":
            lines.append(f"(result {json.dumps(e['result'], ensure_ascii=False)})")
    return lines


def next_id(root: Path = ROOT) -> str:
    names = [p.stem for p in (root / "tests" / "regressions").glob("R*.json")]
    names += [p.stem for p in (state_dir() / "pr").glob("R*.json")]
    return f"R{max([int(n[1:]) for n in names], default=0) + 1:03d}"


def still_failing(report: dict, skills_dir: Path, settings) -> list[dict]:
    """What failed in that drill and has not passed since, with the skills as they are now."""
    memory = Memory(settings)
    return [r for r in report["results"] if not r["passed"]
            and memory.known(Scenario(**r["scenario"]), skills_dir) != []]


def from_drill(report: dict, trace_dir: Path, settings, wanted: str | None = None,
               root: Path = ROOT) -> Case:
    """A failed test call from the last drill that no repair has fixed yet."""
    if all(r["passed"] for r in report["results"]):
        raise FixError("Every call passed in the last drill, so there is nothing to fix.")
    failed = still_failing(report, root / "skills", settings)
    if not failed:
        raise FixError("Every call that failed in the last drill passes now. Run the drill again "
                       "to look for more.")
    if wanted:
        if wanted not in [r["id"] for r in failed]:
            raise FixError(f"{wanted} is not failing. These are: {', '.join(r['id'] for r in failed)}")
        failed = [r for r in failed if r["id"] == wanted]
    result = failed[0]
    events = trace.read(Path(trace_dir) / f"{result['id']}.jsonl")
    scenario = Scenario(**dict(result["scenario"], id=next_id(root)))
    return Case(scenario, result["problems"], transcript(events), f"test call {result['id']}")


def from_call(events: list, chosen: list, reason: str | None, handover: bool, note: str,
              root: Path = ROOT) -> Case:
    """A live call the trainer says went wrong. `chosen` is what should have changed."""
    start = next(e for e in events if e["kind"] == "call_start")
    end = next(e for e in reversed(events) if e["kind"] == "call_end")
    record = next(c for c in customers() if c["phone"] == start["phone"])
    said = [e["text"] for e in events if e["kind"] == "caller"]
    if not said:
        raise FixError("Nobody said anything on that call, so there is nothing to learn from it.")
    bill = record["bills"][-1]["id"] if record["bills"] else ""
    expected = [[name, bill] if name in ON_A_BILL else [name] for name in chosen]
    later = [line for line in said[1:] if not line.strip().isdigit()
             and line.strip().lower().rstrip(".!") not in ("bye", "goodbye", "thanks bye")]
    hebrew = any(HEBREW.search(line) for line in said)
    scenario = Scenario(
        id=next_id(root), kind="live_call", record=record, opening=said[0], expected=expected,
        reason=reason, handover=handover, lines=later, language="Hebrew" if hebrew else "English",
        manner="This repeats an earlier call. What you said in it, in order: "
               + " / ".join(said) + " Say the same kind of things, and answer what you are asked.")
    happened = SimpleNamespace(actions=end["actions"], reason=end["reason"],
                               handed_over=end["handed_over"], violations=end["violations"])
    return Case(scenario, drill.grade(scenario, happened), transcript(events),
                f"live call {start['call']}", note, end.get("at") or time.time())


def report_mistake(events: list, chosen: list, reason: str | None, handover: bool, note: str,
                   model_name: str, root: Path = ROOT) -> tuple[Case, list, list]:
    """The trainer says a live call went wrong. Keep it for fixing and adjust trust.

    Returns the case, the permission levels that dropped, and the changes Rookie
    tried but was not allowed to make. Those are not mistakes in a skill. A case
    with no problems leaves nothing to test.
    """
    case = from_call(events, chosen, reason if reason in REASONS else None, handover, note, root)
    stopped = {e["action"] for e in events if e["kind"] == "gate" and not e["allowed"]}
    blocked = [p.split()[-1] for p in case.problems
               if p.startswith("missing ") and TOOL_FOR.get(p.split()[-1]) in stopped]
    case.problems = [p for p in case.problems if p.split()[-1] not in blocked]
    if not case.problems:
        return case, [], blocked
    case.changed_mind = overrule(case.scenario)
    ledger = Ledger(Policy(), model_name)
    serious = any(p.startswith(drill.SERIOUS) for p in case.problems)
    involved = {drill.SKILL_BEHIND.get(p.split()[-1]) for p in case.problems} - {None}
    lowered = []
    for skill in sorted(involved):
        level = ledger.record(skill, False, serious, case.origin, kept=True)    # reported twice, it counts once
        if level:
            lowered.append(f"{skill} -> {level}")
    ledger.save()
    write_json(state_dir() / "mistake.json", asdict(case))
    return case, lowered, blocked


def saved_mistake(root: Path = ROOT) -> Case | None:
    data = read_json(state_dir() / "mistake.json", dict)
    if data is None:
        return None
    data["scenario"] = Scenario(**dict(data["scenario"], id=next_id(root)))
    return Case(**data)


# ------------------------------------------------------------- the change

def _norm(rule: str) -> str:
    return rule.split(" [")[0].strip().lstrip("- ").rstrip(".").lower()


def not_this(failed_at: float, change: dict, by: str, why: str) -> dict:
    """Write down a change that did not make it, so that the next attempt knows, today or tomorrow."""
    tried = dict(change, by=by, why=why)
    mistake = state_dir() / "mistake.json"
    data = read_json(mistake, dict)
    if data and data["failed_at"] == failed_at:
        data.setdefault("tried", []).append(tried)
        write_json(mistake, data)
    return tried


def _told(number: int, tried: dict) -> str:
    """The lines as well as the reason: "the last line is not from me" says nothing alone."""
    if tried["by"] == "guard":
        return f"Attempt {number} was refused: {tried['why']}"
    if tried["by"] == "tests":
        return f"Attempt {number} ({tried['skill']}: {tried['added']}) {tried['why']}."
    lines = "".join(f"\n  {n}. {rule}" for n, rule in enumerate(tried["added"], 1))
    said = f'said: "{tried["why"]}" Do what that asks.' if tried["why"] else "gave no reason."
    return (f"Attempt {number} passed the tests. It added these lines to {tried['skill']}:{lines}\n"
            f"The trainer turned it down and {said}")


def propose(model, case: Case, skills_dir: Path) -> dict:
    current = skill_files.load_all(skills_dir)
    listing = "\n\n".join(f"## {s.name}: {s.description}\n" + "\n".join(r.line() for r in s.rules)
                          for s in current.values())
    wanted = ", ".join(a[0] for a in case.scenario.expected) or "no account changes"
    prompt = (f"<skills>\n{listing}\n</skills>\n\n"
              f"<handbook>\n{(WORLD_DIR / 'handbook.md').read_text(encoding='utf-8')}</handbook>\n\n"
              f"<call>\n" + "\n".join(case.transcript) + "\n</call>\n\n"
              f"<should_have_happened>{wanted}; call reason {case.scenario.reason}"
              f"{'; passed to a person' if case.scenario.handover else ''}</should_have_happened>\n"
              f"<what_went_wrong>\n" + "\n".join(f"- {p}" for p in case.problems)
              + "\n</what_went_wrong>")
    if case.note:
        prompt += f"\n<trainer_note>{case.note}</trainer_note>"
    if case.tried:
        told = "\n".join(_told(number, tried) for number, tried in enumerate(case.tried, 1))
        prompt += f"\n<earlier_attempts>\n{told}\n</earlier_attempts>"
    text = {"type": "string"}
    rules = [r.text for s in current.values() for r in s.rules]
    fields = {"why": text, "skill": {"type": "string", "enum": list(current)},
              "remove_rules": {"type": "array", "items": {"type": "string", "enum": rules}, "maxItems": MAX_NEW_RULES},
              "add_rules": {"type": "array", "items": text, "maxItems": MAX_NEW_RULES}}
    data, _ = model.structured(SYSTEM, prompt, _shape(fields), effort="high")
    return dict(data, add_rules=data["add_rules"][:MAX_NEW_RULES])


def revise(model, tried: dict) -> dict:
    """The trainer said no, in their own words. Which lines do they mean? Those go, and the rest stays as it was.

    Asked to write the whole change again, a small model brings the same lines back."""
    added, text = dict(enumerate(tried["added"], 1)), {"type": "string"}
    prompt = ("<you_took_out>\n" + "\n".join(f"- {rule}" for rule in tried["removed"]) + "\n</you_took_out>\n"
              "<you_added>\n" + "\n".join(f"{number}. {rule}" for number, rule in added.items()) + "\n</you_added>\n"
              f"<trainer_said>{tried['why']}</trainer_said>")
    data, _ = model.structured(REVISE, prompt, _shape({
        "why": text,
        "leave_out": {"type": "array", "items": {"type": "integer", "enum": [*added] or [0]}, "maxItems": len(added)},
        "add_rules": {"type": "array", "items": text, "maxItems": MAX_NEW_RULES}}), effort="high")
    stays = [rule for number, rule in added.items() if number not in data["leave_out"]]
    return {"why": tried["because"], "heard": data["why"], "skill": tried["skill"],
            "remove_rules": tried["removed"], "add_rules": stays + data["add_rules"][:MAX_NEW_RULES]}


def _shape(fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def apply_change(proposal: dict, skills_dir: Path, source: str) -> tuple[list, list]:
    name = proposal["skill"]
    if name not in skill_files.load_all(skills_dir):
        raise FixError(f"There is no skill called {name}.")
    wanted = {_norm(rule): rule for rule in proposal["add_rules"] if rule.strip()}
    unwanted = {_norm(rule) for rule in proposal["remove_rules"]} - set(wanted)    # taken out and put back: it stays
    if unwanted and name == "identity":
        raise FixError("Identity rules cannot be removed.")
    removed = skill_files.remove_rules(skills_dir, name, lambda r: _norm(r.text) in unwanted)
    kept = {_norm(r.text) for r in skill_files.load_all(skills_dir)[name].rules}
    for norm, rule in wanted.items():
        if norm not in kept:
            skill_files.add_rule(skills_dir, name, rule, source)
    added = [r for r in skill_files.load_all(skills_dir)[name].rules if _norm(r.text) not in kept]
    if not removed and not added:
        raise FixError("The proposal changes nothing.")
    return removed, added


# ------------------------------------------------------------- the proof

@dataclass
class Verification:
    ok: bool
    failure: str = ""
    before: dict = field(default_factory=dict)      # group -> (passed, total)
    after: dict = field(default_factory=dict)
    reproduced: bool = True
    ran: int = 0                                    # test calls run again with the change


class _Bench:
    """Runs test calls in parallel, against the current skills or the changed ones."""

    def __init__(self, settings, model, callers, answers_file: Path, progress):
        self.settings, self.model, self.callers = settings, model, callers
        self.progress = progress
        self.memory = Memory(settings)
        self.recording = SavedModel(answers_file, model)
        self.recording_callers = SavedModel(answers_file, callers) if callers else None

    def run(self, jobs: list) -> dict:
        """jobs: [(name, scenario, skills_dir, record)] -> {name: Result}"""
        def one(job):
            name, scenario, skills_dir, record = job
            model = self.recording if record else self.model
            callers = self.recording_callers if record else self.callers
            log = state_dir() / "traces" / "fix" / f"{name[0]}-{scenario.id}.jsonl"
            result = drill.run_call(scenario, model, skills_dir, self.settings, callers, log)
            self.memory.remember([result], skills_dir)
            return result

        results: dict = {}
        with ThreadPoolExecutor(max_workers=self.settings.workers) as pool:
            running = {pool.submit(one, job): job[0] for job in jobs}
            try:
                for done, future in enumerate(as_completed(running), 1):
                    name = running[future]
                    results[name] = future.result()
                    self.progress("testing", done=done, total=len(jobs), side=name[0],
                                  id=results[name].scenario.id, passed=results[name].passed)
            except ModelError:           # the service failed: do not pay for the rest
                pool.shutdown(cancel_futures=True)
                raise
        return results


def verify(case: Case, current: Path, changed: Path, bench: _Bench, root: Path) -> Verification:
    """The failed call has to pass with the changed skill, and nothing that passed before may fail."""
    groups = {"earlier mistakes": regressions(root / "tests" / "regressions"),
              "visible test calls": suite("visible"), "hidden test calls": suite("hidden")}
    cases = [(group, s) for group, found in groups.items() for s in found]
    known, new = bench.memory.known, ("after", "new")

    # The failed call first: no point running everything if it still fails.
    for _ in range(2):
        after_new = bench.run([(new, case.scenario, changed, True)])[new]
        if after_new.passed:
            break
    if not after_new.passed:
        return Verification(False, f"the failed call still fails: {'; '.join(after_new.problems)}")

    # How things are now. Most of it is known from the last drill.
    results = bench.run([(("before", s.id), s, current, False) for _, s in cases if known(s, current) is None]
                        + [(("before", "new"), case.scenario, current, False)])
    before = {s.id: not known(s, current) for _, s in cases}

    # With the change, only the calls that opened the changed skill. In the others Rookie would see
    # exactly the same text again. Past mistakes always run: GitHub replays the answers saved here.
    jobs = [(("after", s.id), s, changed, group == "earlier mistakes") for group, s in cases
            if group == "earlier mistakes" or known(s, changed) is None]
    results.update(bench.run(jobs))
    bench.run([job for job in jobs if not results[job[0]].passed])   # a model can stumble once

    check = Verification(True, reproduced=not results[("before", "new")].passed, ran=len(jobs))
    broken, hidden_broken = [], 0
    rows = [{"id": case.scenario.id, "group": "the failed call", "before": not check.reproduced,
             "after": True}]
    for group, scenario in cases:
        problems, passed_before = known(scenario, changed), before[scenario.id]
        rows.append({"id": scenario.id, "group": group, "before": passed_before, "after": not problems})
        for table, value in ((check.before, passed_before), (check.after, not problems)):
            passed, total = table.get(group, (0, 0))
            table[group] = (passed + value, total + 1)
        if passed_before and problems:
            if group == "hidden test calls":
                hidden_broken += 1
            else:
                broken.append(f"{scenario.id} ({'; '.join(problems)})")
    bench.progress("verified", rows=rows)
    if broken or hidden_broken:
        check.ok = False
        parts = ([f"broke {', '.join(broken)}"] if broken else []) + (
            [f"broke {hidden_broken} hidden call(s), details withheld"] if hidden_broken else [])
        check.failure = " and ".join(parts)
    return check


# ------------------------------------------------------------- repair

@dataclass
class Repair:
    case: Case
    ok: bool = False
    proposal: dict = field(default_factory=dict)
    removed: list = field(default_factory=list)
    added: list = field(default_factory=list)
    check: Verification | None = None
    before: str = ""            # the skill's file without the change, as it was when the tests ran
    work: Path | None = None
    attempts: int = 0
    seconds: float = 0.0
    model: str = ""

    def change(self) -> dict:
        return {"skill": self.proposal["skill"], "because": self.proposal["why"],
                "removed": [rule.text for rule in self.removed], "added": [rule.text for rule in self.added]}


def repair(case: Case, settings, model, callers, root: Path = ROOT, attempts: int = 3,
           progress=lambda kind, **data: None) -> Repair:
    if not case.problems:
        raise FixError("Tests grade account changes, not wording, and on that measure this call "
                       "was right. Change the skill file by hand if the words were wrong.")
    started = time.monotonic()
    work = Path(tempfile.mkdtemp(prefix="rookie-fix-"))
    current, changed = root / "skills", work / "skills"
    result = Repair(case, work=work, model=model.model)

    def no(by: str, why: str) -> None:
        case.tried.append(not_this(case.failed_at, result.change(), by, why))
        progress("rejected", attempt=attempt, why=why)

    for attempt in range(len(case.tried) + 1, len(case.tried) + 1 + attempts):
        result.attempts, result.removed, result.added = attempt, [], []
        skill_files.copy_folder(current, changed)
        answers = work / "answers.jsonl"
        meta = {"meta": {"provider": settings.provider, "model": settings.model}}
        answers.write_text(json.dumps(meta) + "\n", encoding="utf-8")
        progress("thinking", attempt=attempt)
        last = case.tried[-1] if case.tried else {"by": None}
        result.proposal = (revise(model, last) if last["by"] == "trainer" and last["why"]
                           else propose(model, case, current))
        try:
            told = case.note or any(tried["by"] == "trainer" for tried in case.tried)
            source = f"{'trainer, ' if told else ''}mistake {case.scenario.id}"
            result.removed, result.added = apply_change(result.proposal, changed, source)
        except FixError as error:
            no("guard", str(error))
            continue
        this = result.change()
        if any(all(tried[part] == this[part] for part in ("skill", "removed", "added")) for tried in case.tried):
            no("guard", "exactly this change was tried before")       # a small model likes to repeat itself
            continue
        result.before = (current / f"{this['skill']}.md").read_text(encoding="utf-8")
        progress("proposal", attempt=attempt, skill=this["skill"], why=result.proposal.get("heard") or this["because"],
                 removed=[r.line() for r in result.removed], added=[r.line() for r in result.added])
        result.check = verify(case, current, changed, _Bench(settings, model, callers, answers, progress),
                              root)
        if result.check.ok:
            result.ok = True
            break
        no("tests", result.check.failure)
    result.seconds = time.monotonic() - started
    return result


# ------------------------------------------------------------- what is kept

def test_file(result: Repair) -> str:
    """The new test, with the change it proved, so that studying again keeps the change."""
    data = result.case.to_test()
    data["change"] = {"skill": result.proposal["skill"],
                      "removed": [rule.text for rule in result.removed],
                      "added": [rule.line() for rule in result.added]}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def apply_here(result: Repair, root: Path) -> None:
    """For a trainer with no git: keep the change and the new test in that folder."""
    skill, rid = result.proposal["skill"], result.case.scenario.id
    file = root / "skills" / f"{skill}.md"
    if file.read_text(encoding="utf-8") != result.before:       # or what it learned since then would be lost
        raise FixError(f"The rules for {skill.replace('-', ' ')} have changed since this repair was tested, so the "
                       "tests no longer speak for it. Nothing was changed. Let Rookie repair it again.")
    shutil.copy(result.work / "skills" / f"{skill}.md", file)
    tests = root / "tests" / "regressions"
    tests.mkdir(parents=True, exist_ok=True)
    (tests / f"{rid}.json").write_text(test_file(result), encoding="utf-8")
    settle(skill, result.case.failed_at)


def settle(skill: str, failed_at: float) -> None:
    """The change is in. That mistake is dealt with, and the skill's clean calls were made with other rules."""
    mistake = state_dir() / "mistake.json"
    if (read_json(mistake, dict) or {}).get("failed_at") == failed_at:      # a newer one still waits for its repair
        mistake.unlink()
    ledger = Ledger(Policy())
    if skill in ledger.data:
        ledger.start_over(skill)
        ledger.save()
