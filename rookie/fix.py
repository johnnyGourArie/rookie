"""Turns a failed call into a test, edits one skill, reruns everything, and asks
a person to approve the change.

This code writes only one skill file, one new test and the saved answers, on a
branch of its own. rookie/guard.py checks the same thing again before a merge.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace

from . import drill, guard
from . import skills as skill_files
from .config import ROOT, WORLD_DIR, state_dir
from .gate import Ledger, Policy
from .models import ModelError, SavedModel
from .scenarios import Scenario, regressions, suite
from .tools import REASONS

MAX_NEW_RULES = 3
CHOICES = [("waive_late_fee", "cancel the late fee"), ("payment_plan", "split the bill in installments"),
           ("payment_link", "send a payment link"), ("travel_bundle", "add the travel bundle"),
           ("usage_alert", "turn on the usage alert"), ("stay_discount", "give the stay discount"),
           ("credit", "give money back")]
ON_A_BILL = ("waive_late_fee", "payment_plan", "payment_link")
# The tool behind each kind of account change.
TOOL_FOR = {"waive_late_fee": "waive_late_fee", "payment_plan": "create_payment_plan",
            "payment_link": "send_payment_link", "travel_bundle": "add_travel_bundle",
            "usage_alert": "turn_on_usage_alert", "stay_discount": "apply_stay_discount",
            "credit": "give_credit"}

SYSTEM = """You repair the skill files of Rookie, a phone agent at Hoopoe Telecom. A call went wrong. Change exactly one skill so that calls like this go right, without changing what happens on other calls.

In `remove_rules`, copy the text of rules that caused the mistake, and only those. In `add_rules`, write at most three short instructions. A rule has to work for any customer, so never mention a name, a number that identifies someone, or a test. State conditions exactly: how long, how much, how often. Never weaken the identity check. In `why`, explain the change in one sentence."""


class FixError(Exception):
    pass


@dataclass
class Case:
    scenario: Scenario          # its id is R001, R002, ...
    problems: list
    transcript: list
    origin: str                 # where the mistake was seen
    note: str = ""              # what the trainer said about it
    failed_at: float = field(default_factory=time.time)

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


def from_drill(report: dict, trace_dir: Path, wanted: str | None = None, root: Path = ROOT) -> Case:
    """A failed test call from the last drill."""
    failed = [r for r in report["results"] if not r["passed"] and wanted in (None, r["id"])]
    if not failed:
        raise FixError(f"No failed test call{' called ' + wanted if wanted else ''} in the last drill.")
    result = failed[0]
    path = Path(trace_dir) / f"{result['id']}.jsonl"
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    scenario = Scenario(**dict(result["scenario"], id=next_id(root)))
    return Case(scenario, result["problems"], transcript(events), f"test call {result['id']}")


def from_call(events: list, chosen: list, reason: str | None, handover: bool, note: str,
              root: Path = ROOT) -> Case:
    """A live call the trainer says went wrong. `chosen` is what should have changed."""
    start = next(e for e in events if e["kind"] == "call_start")
    end = next(e for e in reversed(events) if e["kind"] == "call_end")
    customers = json.loads((WORLD_DIR / "customers.json").read_text(encoding="utf-8"))
    record = next(c for c in customers if c["phone"] == start["phone"])
    said = [e["text"] for e in events if e["kind"] == "caller"]
    bill = record["bills"][-1]["id"]
    expected = [[name, bill] if name in ON_A_BILL else [name] for name in chosen]
    later = [line for line in said[1:] if not line.strip().isdigit()
             and line.strip().lower().rstrip(".!") not in ("bye", "goodbye", "thanks bye")]
    hebrew = any("\u0590" <= ch <= "\u05ff" for line in said for ch in line)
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
    ledger = Ledger(Policy(), model_name)
    serious = any(p.startswith(drill.SERIOUS) for p in case.problems)
    involved = {drill.SKILL_BEHIND.get(p.split()[-1]) for p in case.problems} - {None}
    lowered = []
    for skill in sorted(involved):
        level = ledger.record(skill, False, serious)
        if level:
            lowered.append(f"{skill} -> {level}")
    ledger.save()
    (state_dir() / "mistake.json").write_text(
        json.dumps(asdict(case), indent=2, ensure_ascii=False), encoding="utf-8")
    return case, lowered, blocked


def saved_mistake(root: Path = ROOT) -> Case | None:
    path = state_dir() / "mistake.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["scenario"] = Scenario(**dict(data["scenario"], id=next_id(root)))
    return Case(**data)


# ------------------------------------------------------------- the change

def _norm(rule: str) -> str:
    return rule.split(" [")[0].strip().lstrip("- ").rstrip(".").lower()


def propose(model, case: Case, skills_dir: Path, feedback: list) -> dict:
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
    if feedback:
        prompt += "\n<earlier_attempts>\n" + "\n".join(feedback) + "\n</earlier_attempts>"
    text = {"type": "string"}
    schema = {"type": "object", "additionalProperties": False,
              "required": ["skill", "remove_rules", "add_rules", "why"],
              "properties": {"skill": {"type": "string", "enum": list(current)},
                             "remove_rules": {"type": "array", "items": text},
                             "add_rules": {"type": "array", "items": text}, "why": text}}
    data, _ = model.structured(SYSTEM, prompt, schema, effort="high")
    return data


def apply_change(proposal: dict, skills_dir: Path, source: str) -> tuple[list, list]:
    name = proposal["skill"]
    if name not in skill_files.load_all(skills_dir):
        raise FixError(f"There is no skill called {name}.")
    unwanted = {_norm(rule) for rule in proposal["remove_rules"]}
    if unwanted and name == "identity":
        raise FixError("Identity rules cannot be removed.")
    removed = skill_files.remove_rules(skills_dir, name, lambda r: _norm(r.text) in unwanted)
    kept = {r.text for r in skill_files.load_all(skills_dir)[name].rules}
    for rule in [r for r in proposal["add_rules"] if r.strip()][:MAX_NEW_RULES]:
        skill_files.add_rule(skills_dir, name, rule, source)
    added = [r for r in skill_files.load_all(skills_dir)[name].rules if r.text not in kept]
    if not removed and not added:
        raise FixError("The proposal changes nothing.")
    return removed, added


# ------------------------------------------------------------- the proof

def _cache_key(scenario: Scenario, skills_dir: Path, settings) -> str:
    rules = "".join(p.read_text(encoding="utf-8") for p in sorted(Path(skills_dir).glob("*.md")))
    text = json.dumps([settings.provider, settings.model, settings.effort, rules,
                       scenario.to_dict()], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def _cache() -> dict:
    path = state_dir() / "results-cache.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def remember(results: list, skills_dir: Path, settings) -> None:
    """Keep what each test call did with these skills, to show "before" without rerunning."""
    cache = _cache()
    for r in results:
        cache[_cache_key(r.scenario, skills_dir, settings)] = r.problems
    (state_dir() / "results-cache.json").write_text(json.dumps(cache), encoding="utf-8")


@dataclass
class Verification:
    ok: bool
    failure: str = ""
    before: dict = field(default_factory=dict)      # group -> (passed, total)
    after: dict = field(default_factory=dict)
    reproduced: bool = True


class _Bench:
    """Runs test calls in parallel, against the current skills or the changed ones."""

    def __init__(self, settings, model, callers, answers_file: Path, progress):
        self.settings, self.model, self.callers = settings, model, callers
        self.progress = progress
        self.recording = SavedModel(answers_file, model)
        self.recording_callers = SavedModel(answers_file, callers) if callers else None

    def run(self, jobs: list) -> dict:
        """jobs: [(name, scenario, skills_dir, record)] -> {name: Result}"""
        def one(job):
            name, scenario, skills_dir, record = job
            model = self.recording if record else self.model
            callers = self.recording_callers if record else self.callers
            trace = state_dir() / "traces" / "fix" / f"{name[0]}-{scenario.id}.jsonl"
            return drill.run_call(scenario, model, skills_dir, self.settings, callers, trace)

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
    groups = {"earlier mistakes": regressions(root / "tests" / "regressions"),
              "visible test calls": suite("visible"), "hidden test calls": suite("hidden")}
    new = ("after", "new")

    # The failed call first: no point running everything if it still fails.
    for _ in range(2):
        after_new = bench.run([(new, case.scenario, changed, True)])[new]
        if after_new.passed:
            break
    if not after_new.passed:
        return Verification(False, f"the failed call still fails: {'; '.join(after_new.problems)}")

    cases = [(group, s) for group, found in groups.items() for s in found]
    jobs = [(("after", s.id), s, changed, group == "earlier mistakes") for group, s in cases]
    cache = _cache()
    jobs += [(("before", s.id), s, current, False) for _, s in cases
             if _cache_key(s, current, bench.settings) not in cache]
    jobs.append((("before", "new"), case.scenario, current, False))
    results = bench.run(jobs)
    again = [job for job in jobs if job[0][0] == "after" and not results[job[0]].passed]
    if again:                       # a model can stumble once; a real break fails twice
        results.update(bench.run(again))

    check = Verification(True, reproduced=not results[("before", "new")].passed)
    broken, hidden_broken = [], 0
    rows = [{"id": case.scenario.id, "group": "the failed call", "before": not check.reproduced,
             "after": True}]
    for group, scenario in cases:
        old = results.get(("before", scenario.id))
        passed_before = old.passed if old else not cache[_cache_key(scenario, current, bench.settings)]
        now = results[("after", scenario.id)]
        rows.append({"id": scenario.id, "group": group, "before": passed_before, "after": now.passed})
        for table, value in ((check.before, passed_before), (check.after, now.passed)):
            passed, total = table.get(group, (0, 0))
            table[group] = (passed + value, total + 1)
        if passed_before and not now.passed:
            if group == "hidden test calls":
                hidden_broken += 1
            else:
                broken.append(f"{scenario.id} ({'; '.join(now.problems)})")
    remember([r for name, r in results.items() if name[0] == "before"], current, bench.settings)
    remember([r for name, r in results.items() if name[0] == "after"], changed, bench.settings)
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
    work: Path | None = None
    attempts: int = 0
    seconds: float = 0.0
    model: str = ""


def repair(case: Case, settings, model, callers, root: Path = ROOT, attempts: int = 3,
           progress=lambda kind, **data: None) -> Repair:
    if not case.problems:
        raise FixError("Tests grade account changes, not wording, and on that measure this call "
                       "was right. Change the skill file by hand if the words were wrong.")
    started = time.monotonic()
    work = Path(tempfile.mkdtemp(prefix="rookie-fix-"))
    current, changed = root / "skills", work / "skills"
    result = Repair(case, work=work, model=model.model)
    feedback: list = []
    for attempt in range(1, attempts + 1):
        result.attempts = attempt
        skill_files.copy_folder(current, changed)
        answers = work / "answers.jsonl"
        meta = {"meta": {"provider": settings.provider, "model": settings.model}}
        answers.write_text(json.dumps(meta) + "\n", encoding="utf-8")
        progress("thinking", attempt=attempt)
        result.proposal = propose(model, case, current, feedback)
        try:
            source = f"{'trainer, ' if case.note else ''}mistake {case.scenario.id}"
            result.removed, result.added = apply_change(result.proposal, changed, source)
        except FixError as error:
            feedback.append(f"Attempt {attempt} was refused: {error}")
            progress("rejected", why=str(error))
            continue
        progress("proposal", skill=result.proposal["skill"], why=result.proposal["why"],
                 removed=[r.line() for r in result.removed], added=[r.line() for r in result.added])
        result.check = verify(case, current, changed, _Bench(settings, model, callers, answers, progress),
                              root)
        if result.check.ok:
            result.ok = True
            break
        feedback.append(f"Attempt {attempt} ({result.proposal['skill']}: "
                        f"{result.proposal['add_rules']}) {result.check.failure}.")
        progress("rejected", why=result.check.failure)
    result.seconds = time.monotonic() - started
    return result


# ------------------------------------------------------------- the pull request

def _run(command: list, cwd: Path) -> str:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        raise FixError(f"{' '.join(command[:3])} failed: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def _git(root: Path, *args) -> str:
    return _run(["git", *args], root)


def identity(root: Path) -> list:
    """Git needs an author. Use the machine's, or Rookie's if it has none."""
    done = subprocess.run(["git", "config", "user.email"], cwd=root, capture_output=True)
    return [] if done.stdout.strip() else ["-c", "user.name=Rookie", "-c", "user.email=rookie@localhost"]


def check_clean(root: Path = ROOT, pr: bool = False) -> None:
    """A fix is a change to what is committed, so what Rookie knows has to be committed.

    Checked before the repair starts, so no model time is spent on a fix that cannot be sent.
    """
    try:
        _git(root, "rev-parse", "--verify", "HEAD")
    except (FixError, FileNotFoundError):
        raise FixError("Fixes are pull requests, so this needs a git repository with a commit.")
    if _git(root, "status", "--porcelain", "--", "skills", "tests"):
        raise FixError("There are uncommitted changes. Commit what Rookie learned first:\n"
                       "  git add skills tests && git commit -m 'What Rookie knows now'")
    if pr:
        if not shutil.which("gh"):
            raise FixError("A pull request needs the GitHub CLI: https://cli.github.com")
        base = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
        try:
            ahead = _git(root, "rev-list", "--count", f"origin/{base}..{base}")
        except FixError:
            raise FixError(f"Put the repository on GitHub first: git push -u origin {base}")
        if ahead != "0":
            raise FixError(f"Push {base} first (git push), so the pull request shows only the fix.")


def learned(root: Path = ROOT) -> bool:
    """Is there something new in skills/ that is not committed yet?"""
    try:
        return bool(_git(root, "status", "--porcelain", "--", "skills"))
    except (FixError, FileNotFoundError):
        return False


def commit_learning(root: Path = ROOT) -> None:
    _git(root, "add", "skills")
    _git(root, *identity(root), "commit", "-q", "-m",
         "Rookie learns from the calls and the trainer", "--", "skills")


def pull_request_text(result: Repair) -> str:
    case, check = result.case, result.check
    lines = [f"**What went wrong** ({case.origin})", ""]
    lines += [f"- {p}" for p in case.problems]
    if case.note:
        lines += ["", f"Trainer's note: {case.note}"]
    lines += ["", f"**The change**, in `skills/{result.proposal['skill']}.md` only", "", "```diff"]
    lines += [f"-{r.line()[1:]}" for r in result.removed] + [f"+{r.line()[1:]}" for r in result.added]
    lines += ["```", "", result.proposal["why"], "", "**Test calls passed**", "",
              "| | before | after |", "|---|---|---|",
              f"| the failed call | {'no' if check.reproduced else 'yes on replay'} | yes |"]
    for group, (passed, total) in check.after.items():
        lines.append(f"| {group} | {check.before[group][0]}/{total} | {passed}/{total} |")
    lines += ["", "**The call**", "", "```", *transcript_lines(case), "```", "",
              f"Model: {result.model}. Proposed and tested in {result.seconds:.0f}s, "
              f"attempt {result.attempts}."]
    return "\n".join(lines) + "\n"


def transcript_lines(case: Case) -> list[str]:
    return [line for line in case.transcript if not line.startswith("(")]


def publish(result: Repair, root: Path = ROOT, open_pr: bool = False) -> dict:
    """Commit the change on its own branch; push it and open a pull request if asked."""
    case, skill, rid = result.case, result.proposal["skill"], result.case.scenario.id
    base = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    branch = f"rookie/fix-{rid}"
    if _git(root, "branch", "--list", branch):
        branch += f"-{int(time.time())}"
    tree = result.work / "tree"
    _git(root, "worktree", "add", "-q", "-b", branch, str(tree), "HEAD")
    try:
        shutil.copy(result.work / "skills" / f"{skill}.md", tree / "skills" / f"{skill}.md")
        tests = tree / "tests" / "regressions"
        tests.mkdir(parents=True, exist_ok=True)
        (tests / f"{rid}.json").write_text(test_file(result), encoding="utf-8")
        shutil.copy(result.work / "answers.jsonl", tree / "tests" / "saved_answers.jsonl")
        _git(tree, "add", "skills", "tests")
        title = f"Rookie fixes mistake {rid} in {skill}"
        _git(tree, *identity(tree), "commit", "-q", "-m", f"{title}\n\n{result.proposal['why']}")
    finally:
        _git(root, "worktree", "remove", "--force", str(tree))
    problems = guard.check(base, branch, root)
    if problems:
        raise FixError("The change touches more than it may: " + "; ".join(problems))

    folder = state_dir() / "pr"
    folder.mkdir(exist_ok=True)
    body = folder / f"{rid}.md"
    body.write_text(pull_request_text(result), encoding="utf-8")
    record = {"id": rid, "title": title, "branch": branch, "base": base, "skill": skill, "url": None,
              "failed_at": case.failed_at, "proposed_at": time.time(), "approved_at": None,
              "body": str(body)}
    _save_record(record)
    if open_pr:
        _git(root, "push", "-q", "-u", "origin", branch)
        record["url"] = _run(["gh", "pr", "create", "--head", branch, "--base", base,
                              "--title", title, "--body-file", str(body)], root).splitlines()[-1]
        _save_record(record)
    return record


def _save_record(record: dict) -> None:
    (state_dir() / "pr" / f"{record['id']}.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8")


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
    shutil.copy(result.work / "skills" / f"{skill}.md", root / "skills" / f"{skill}.md")
    tests = root / "tests" / "regressions"
    tests.mkdir(parents=True, exist_ok=True)
    (tests / f"{rid}.json").write_text(test_file(result), encoding="utf-8")


def pending() -> list[dict]:
    found = [json.loads(p.read_text(encoding="utf-8")) for p in (state_dir() / "pr").glob("R*.json")]
    return sorted((r for r in found if not r["approved_at"]), key=lambda r: r["proposed_at"])


def approve(rid: str | None = None, root: Path = ROOT) -> dict:
    """The trainer's yes. Merges the branch (on GitHub if there is a pull request)."""
    waiting = [r for r in pending() if rid in (None, r["id"])]
    if not waiting:
        raise FixError("No fix is waiting for approval.")
    record = waiting[-1]
    current = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if current != record["base"]:
        raise FixError(f"Switch to {record['base']} first (you are on {current}).")
    if record["url"]:
        state = _run(["gh", "pr", "view", record["url"], "--json", "state", "-q", ".state"], root)
        if state == "OPEN":
            _run(["gh", "pr", "merge", record["url"], "--merge"], root)
        elif state != "MERGED":
            raise FixError(f"The pull request is {state.lower()}.")
        _git(root, "pull", "-q", "--ff-only")
    else:
        problems = guard.check("HEAD", record["branch"], root)
        if problems:
            raise FixError("Not merging: " + "; ".join(problems))
        try:
            _git(root, *identity(root), "merge", "-q", "--no-ff", "-m", f"Approve fix {record['id']}",
                 record["branch"])
        except FixError:
            subprocess.run(["git", "merge", "--abort"], cwd=root, capture_output=True)
            raise
        _git(root, "branch", "-q", "-d", record["branch"])
    record["approved_at"] = time.time()
    _save_record(record)
    ledger = Ledger(Policy())
    if record["skill"] in ledger.data:          # the rules changed, so the clean run starts over
        ledger.data[record["skill"]]["streak"] = 0
        ledger.save()
    return record


def waiting_time(record: dict) -> str:
    seconds = int(record["approved_at"] - record["failed_at"])
    return f"{seconds // 60}m{seconds % 60:02d}s"
