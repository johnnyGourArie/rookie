"""python -m rookie <command>. Run with --help for the list."""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import subprocess
import tempfile
import time
from pathlib import Path

from . import ask, chart, config, console, drill, fix, gate, models, scenarios, shadow, skills
from .loop import GREETING, Call
from .tools import REASONS, Account
from .trace import Trace


def customers() -> list[dict]:
    return json.loads((config.WORLD_DIR / "customers.json").read_text(encoding="utf-8"))


def find_customer(phone: str) -> dict:
    for record in customers():
        if record["phone"] == phone:
            return record
    raise SystemExit(f"No customer with number {phone}. See world/customers.json.")


def terminal_approver(action: str, args: dict, skill: str) -> bool:
    question = f"\n  Rookie asks: may I {console.describe(action, args)}? [y/N] "
    return input(console.yellow(question)).strip().lower().startswith("y")


def cmd_chat(args) -> None:
    settings = config.load(args.provider, args.model)
    record = find_customer(args.customer)
    policy = gate.Policy()
    model = models.load(settings)
    ledger = gate.Ledger(policy, model.model)
    path = config.state_dir() / "traces" / f"{Trace().id}.jsonl"
    trace = Trace(path, lambda e: console.show(e, caller=False, detail=not args.quiet))
    call = Call(model, Account(record), gate.Gate(policy, ledger, terminal_approver),
                trace, config.SKILLS_DIR, settings)
    print(console.dim(f"You are {record['name']}. Your ID ends {record['id_last4']}. "
                      "Say 'bye' to hang up."))
    if all(ledger.level(s) == "watch" for s in policy.skills()):
        print(console.dim("Every skill is still at 'watch', so Rookie cannot change anything yet.\n"
                          "As the trainer you can allow it: python -m rookie levels set all ask_first"))
    print(f"\n{console.bold(console.green('Rookie:'))} {GREETING}")
    while not call.over:
        try:
            text = input(console.bold("You: ")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        call.hear(text)
        if text.lower().rstrip(".!") in ("bye", "goodbye") or text.lower().endswith("bye."):
            break
    account = call.account
    trace.log("call_end", actions=account.actions, reason=account.reason,
              handed_over=account.handed_over, violations=account.violations, at=time.time())
    cost = f"${trace.cost:.4f}" if trace.cost_known else "not priced"
    print(console.dim(f"\nAccount changes: {account.actions or 'none'} | call reason: "
                      f"{account.reason or 'not logged'} | cost: {cost} | log: {path}"))
    if not args.no_review:
        review(trace.events, account, model.model)


def ask_line(prompt: str, default: str = "") -> str:
    try:
        return input(prompt).strip() or default
    except (EOFError, KeyboardInterrupt):
        return default


def review(events: list, account, model_name: str) -> None:
    """The trainer's say after a live call. A mistake is kept, ready to be fixed."""
    if not ask_line(console.bold("\nDid Rookie get that right? [Y/n] "), "y").lower().startswith("n"):
        return
    print("Which account changes should this call have made? Numbers, or just Enter for none.")
    for number, (_, label) in enumerate(fix.CHOICES, 1):
        print(f"  {number} {label}")
    picks = [int(p) for p in ask_line("> ").replace(",", " ").split() if p.isdigit()]
    chosen = [fix.CHOICES[p - 1][0] for p in picks if 1 <= p <= len(fix.CHOICES)]
    reason = ask_line(f"The right call reason ({', '.join(REASONS)}) "
                      f"[{account.reason or 'other'}]: ", account.reason or "other")
    handover = ask_line("Should it have gone to a person? [y/N] ", "n").lower().startswith("y")
    note = ask_line("Anything Rookie should know? (optional) ")
    case = fix.from_call(events, chosen, reason if reason in REASONS else account.reason,
                         handover, note)
    if not case.problems:
        print("Tests grade account changes, not wording, and on that measure the call was right.\n"
              "If the words were wrong, edit the skill file.")
        return
    print(console.red(f"Recorded: {'; '.join(case.problems)}"))
    ledger = gate.Ledger(gate.Policy(), model_name)
    serious = any(p.startswith(drill.SERIOUS) for p in case.problems)
    involved = {drill.SKILL_BEHIND.get(p.split()[-1]) for p in case.problems} - {None}
    for skill in involved:
        lowered = ledger.record(skill, False, serious)
        if lowered:
            print(console.yellow(f"  level: {skill} -> {lowered}"))
    ledger.save()
    (config.state_dir() / "mistake.json").write_text(
        json.dumps(dataclasses.asdict(case), indent=2, ensure_ascii=False), encoding="utf-8")
    print("Fix it: python -m rookie fix")


def show_progress(kind: str, **data) -> None:
    if kind == "thinking":
        print(console.dim(f"\nAttempt {data['attempt']}: reading the failed call..."))
    elif kind == "proposal":
        print(f"Change to skill {console.bold(data['skill'])}: {data['why']}")
        for line in data["removed"]:
            print(console.red(f"  {line}"))
        for line in data["added"]:
            print(console.green("  +" + line[1:]))
    elif kind == "testing":
        end = "\n" if data["done"] == data["total"] else ""
        print(f"\r  test calls: {data['done']}/{data['total']}", end=end, flush=True)
    elif kind == "rejected":
        print(console.red(f"  Not good enough: {data['why']}"))


def pick_case(args) -> fix.Case:
    saved = config.state_dir() / "mistake.json"
    if not args.case and saved.exists():
        data = json.loads(saved.read_text(encoding="utf-8"))
        data["scenario"] = scenarios.Scenario(**dict(data["scenario"], id=fix.next_id()))
        return fix.Case(**data)
    report = config.state_dir() / "drill.json"
    if not report.exists():
        raise SystemExit("Nothing to fix. Make a call (chat) or run the test calls (drill) first.")
    return fix.from_drill(json.loads(report.read_text(encoding="utf-8")),
                          config.state_dir() / "traces" / "drill", args.case)


def cmd_fix(args) -> None:
    fix.check_clean()
    case = pick_case(args)
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    model = models.load(settings)
    print(f"Mistake {case.scenario.id} ({case.origin}): {'; '.join(case.problems)}")
    result = fix.repair(case, settings, model, caller_model(settings), progress=show_progress)
    if not result.ok:
        raise SystemExit(f"\nNo safe fix after {result.attempts} attempts. Nothing was changed.")
    record = fix.publish(result, open_pr=args.pr)
    (config.state_dir() / "mistake.json").unlink(missing_ok=True)
    print("\n" + Path(record["body"]).read_text(encoding="utf-8"))
    where = record["url"] or f"branch {record['branch']} (not pushed)"
    print(f"Waiting for your approval: {where}\n  python -m rookie approve")


def cmd_approve(args) -> None:
    record = fix.approve(args.id)
    print(f"Approved {record['id']}: merged into {record['base']}. "
          f"Failed call to approved fix: {fix.waiting_time(record)}.")


def offer_commit(ask_first: bool) -> None:
    """Fixes are changes to what is committed, so offer to commit what was learned."""
    later = "Commit it before the first fix: git add skills && git commit -m 'What Rookie knows now'"
    def git(*command):
        return subprocess.run(["git", "-C", str(config.ROOT), *command],
                              capture_output=True, text=True)
    try:
        if not git("status", "--porcelain", "--", "skills").stdout.strip():
            return
    except FileNotFoundError:
        return
    if not ask_first or not ask_line("Commit what Rookie learned to git? [Y/n] ", "y").lower().startswith("y"):
        print(console.dim(later))
        return
    git("add", "skills")
    done = git(*fix.identity(config.ROOT), "commit", "-q", "-m", "Rookie learns from the calls and the trainer", "--", "skills")
    print(console.dim("Committed." if not done.returncode else later))


def cmd_levels(args) -> None:
    policy = gate.Policy()
    ledger = gate.Ledger(policy)
    if args.change:
        if len(args.change) != 3 or args.change[0] != "set":
            raise SystemExit("Usage: python -m rookie levels set <skill|all> <level>")
        _, skill, level = args.change
        for name in policy.skills() if skill == "all" else [skill]:
            if name not in policy.skills():
                raise SystemExit(f"Skills with actions: {', '.join(policy.skills())}")
            ledger.set(name, level)
    for name in policy.skills():
        streak = ledger.data[name]["streak"]
        bound = f", about {gate.lower_bound(streak):.0%} reliable" if streak else ""
        earned = ledger.data[name].get("model") or ""
        by = " (set by you)" if ledger.data[name].get("set_by_trainer") else f"  {earned}" if streak else ""
        print(f"{name:12} {ledger.level(name):10} {streak} clean calls in a row{bound}{by}")


def caller_model(settings, answers=None):
    """Who plays the customer: a script for the stand-in, a small model otherwise."""
    if settings.provider == "standin":
        return None
    return models.load(settings, settings.customer_model, answers, effort="low")


def stand_in_warning(settings) -> None:
    if settings.provider == "standin":
        print(console.yellow("STAND-IN run: a scripted model. These numbers measure nothing real."))


def cmd_drill(args) -> None:
    if args.answers == "replay":
        meta = models.saved_meta()
        if meta is None:
            if args.if_saved:
                print("No saved answers yet, so nothing to replay.")
                return
            raise SystemExit("No saved answers. Record some: python -m rookie drill --answers record")
        settings = config.load(meta["provider"], meta["model"])
    else:
        settings = config.load(args.provider, args.model)
        if args.answers == "record":
            models.start_recording(settings)
    stand_in_warning(settings)
    model = models.load(settings, answers=args.answers)
    callers = caller_model(settings, args.answers)
    calls = scenarios.suite(args.split, args.per_kind)
    if args.regressions:
        calls = scenarios.regressions()
        if not calls:
            print("No regression tests yet.")
            return
    if args.compare:
        compare(model, settings, callers)
        return
    report = drill.run(calls, model, config.SKILLS_DIR, settings, callers)
    print(report.text())
    if args.answers != "replay":
        fix.remember(report.results, config.SKILLS_DIR, settings)
    (config.state_dir() / "drill.json").write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    if not args.answers and not args.regressions and args.split == "visible":
        ledger = gate.Ledger(gate.Policy(), model.model)
        for change in drill.update_levels(report, ledger):
            print(f"  level: {change}")
    if args.strict and report.passed < report.total:
        raise SystemExit(1)


def cmd_exam(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    model = models.load(settings)
    report = drill.run(scenarios.exam(args.skill, args.calls), model, config.SKILLS_DIR,
                       settings, caller_model(settings), traces="exam")
    print(report.text())
    ledger = gate.Ledger(gate.Policy(), model.model)
    drill.update_levels(report, ledger)
    print(f"{args.skill} is now at '{ledger.level(args.skill)}' "
          f"({ledger.data[args.skill]['streak']} clean calls in a row).")


def compare(model, settings, callers) -> None:
    findings_file = config.state_dir() / "findings.json"
    if not findings_file.exists():
        raise SystemExit("Nothing learned yet. Run: python -m rookie learn")
    findings = json.loads(findings_file.read_text(encoding="utf-8"))
    calls = scenarios.suite("hidden")
    rows, runs = [], {}
    with tempfile.TemporaryDirectory() as folder:
        for name, label in drill.KNOWLEDGE:
            version = drill.build_versions(Path(folder), findings, ask.load())[name]
            report = drill.run(calls, model, version, settings, callers, traces=name)
            fix.remember(report.results, version, settings)
            print(f"\n{label}:\n{report.text()}")
            rows.append((label, report.passed))
            runs[name] = report.to_dict()
    results = config.ROOT / "results"
    if settings.provider == "standin":        # never overwrite real results with fake ones
        results = config.state_dir() / "results"
    results.mkdir(parents=True, exist_ok=True)
    (results / "scores.json").write_text(json.dumps(runs, indent=2, ensure_ascii=False), "utf-8")
    subtitle = (f"{len(calls)} hidden test calls, graded by account changes. "
                f"Model: {model.model}, {datetime.date.today():%d %b %Y}.")
    (results / "scores.svg").write_text(
        chart.svg(rows, len(calls), subtitle, settings.provider == "standin"), "utf-8")
    print(f"\nChart: {results / 'scores.svg'}")


def show_findings(findings: list) -> None:
    headings = {"copy": "Copy", "dont_copy": "Don't copy", "ask": "Ask a person"}
    for verdict, heading in headings.items():
        print(console.bold(f"\n{heading}"))
        for f in (f for f in findings if f["verdict"] == verdict):
            print(f"  [{f['skill']}] {f['rule']}")
            print(console.dim(f"      seen in {len(f['calls'])} calls: {', '.join(f['calls'])}"))


def typed_answer(model):
    def answer(number, total, finding, text):
        print(console.bold(f"\nQuestion {number} of {total}."), text)
        print("  [1] do what the representatives do   [2] follow the handbook   "
              "or type your own rule")
        said = ""
        while not said:
            said = input(console.bold("Trainer: ")).strip()
        if said == "1":
            return "calls", "", "Do what the representatives do."
        if said == "2":
            return "handbook", "", "Follow the handbook."
        return (*ask.interpret(model, finding, said), said)
    return answer


def scripted_answer(number, total, finding, text):
    decision = scenarios.decisions().get(ask.habit_of(finding), "handbook")
    said = "Do what the representatives do." if decision == "calls" else "Follow the handbook."
    print(console.bold(f"\nQuestion {number} of {total}."), text)
    print(f"Trainer (from the answer key): {said}")
    return decision, "", said


def cmd_learn(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    model = models.load(settings)
    print(f"Reading the handbook and {len(shadow.call_ids())} calls with {model.model}...")
    findings, dropped, reply = shadow.learn(model)
    (config.state_dir() / "findings.json").write_text(
        json.dumps(findings, indent=2, ensure_ascii=False), encoding="utf-8")
    show_findings(findings)
    if dropped:
        print(console.dim(f"\nDropped {len(dropped)} finding(s) with no real call behind them."))
    result = shadow.score(findings)
    print(f"\nAnswer key: found {result['found']} of {result['total']} planted habits, "
          f"copied {result['copied_bad_habits']} bad ones.")
    for row in result["rows"]:
        mark = "ok" if row["verdict"] == row["expected"] else "DIFFERS"
        print(console.dim(f"  {row['habit']:16} expected {row['expected']:9} "
                          f"got {row['verdict'] or 'nothing':9} {mark}"))
    skills.copy_folder(config.DAY_ONE_DIR, config.SKILLS_DIR)
    shadow.apply(findings, config.SKILLS_DIR)
    answers = ask.interview(findings, scripted_answer if args.auto else typed_answer(model))
    ask.save(answers)
    ask.apply(answers, config.SKILLS_DIR)
    print(f"\nSaved to skills/. Rookie now knows {count_rules()} rules; each names its source.")
    offer_commit(ask_first=not args.auto)


def count_rules() -> int:
    return sum(len(s.rules) for s in skills.load_all(config.SKILLS_DIR).values())


def cmd_reset(args) -> None:
    skills.copy_folder(config.DAY_ONE_DIR, config.SKILLS_DIR)
    for name in ("levels.json", "findings.json", "answers.json", "mistake.json",
                 "results-cache.json", "drill.json"):
        (config.state_dir() / name).unlink(missing_ok=True)
    print("Rookie is back to its first day: handbook skills only, every level at 'watch'.")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--provider", choices=list(config.DEFAULT_MODELS),
                        help="anthropic (default), openai, or standin (scripted, for tests)")
    common.add_argument("--model", help="model name, if not the provider's default")

    parser = argparse.ArgumentParser(prog="python -m rookie", description="Rookie, a new phone agent.")
    sub = parser.add_subparsers(dest="command", required=True)

    chat = sub.add_parser("chat", parents=[common], help="call Rookie by typing")
    chat.add_argument("--customer", default="050-000-0001", help="the number you are calling from")
    chat.add_argument("--quiet", action="store_true", help="show only the conversation")
    chat.add_argument("--no-review", action="store_true", help="don't ask if the call went well")
    chat.set_defaults(run=cmd_chat)

    levels = sub.add_parser("levels", help="show or set what each skill may do")
    levels.add_argument("change", nargs="*", help="set <skill|all> <watch|suggest|ask_first|alone>")
    levels.set_defaults(run=cmd_levels)

    drill_cmd = sub.add_parser("drill", parents=[common], help="run fake customers and grade")
    drill_cmd.add_argument("--split", choices=["visible", "hidden"], default="visible")
    drill_cmd.add_argument("--per-kind", type=int, default=2, help="calls of each kind")
    drill_cmd.add_argument("--answers", choices=["record", "replay"], help="save or reuse model answers")
    drill_cmd.add_argument("--if-saved", action="store_true", help="with replay: skip if none saved")
    drill_cmd.add_argument("--regressions", action="store_true", help="run the calls that once failed")
    drill_cmd.add_argument("--strict", action="store_true", help="exit with an error on any failure")
    drill_cmd.add_argument("--compare", action="store_true",
                           help="handbook vs. calls vs. the three answers, with a chart")
    drill_cmd.set_defaults(run=cmd_drill)

    exam = sub.add_parser("exam", parents=[common], help="35 test calls on one skill")
    exam.add_argument("skill")
    exam.add_argument("--calls", type=int, default=35)
    exam.set_defaults(run=cmd_exam)

    learn = sub.add_parser("learn", parents=[common], help="start from the handbook, read the calls, ask three questions")
    learn.add_argument("--auto", action="store_true", help="answer from the answer key")
    learn.set_defaults(run=cmd_learn)

    fix_cmd = sub.add_parser("fix", parents=[common],
                             help="turn a mistake into a test, change one skill, ask for approval")
    fix_cmd.add_argument("--case", help="a failed test call from the last drill")
    fix_cmd.add_argument("--pr", action="store_true", help="push the branch and open a pull request")
    fix_cmd.set_defaults(run=cmd_fix)

    approve = sub.add_parser("approve", help="merge the fix that is waiting")
    approve.add_argument("id", nargs="?")
    approve.set_defaults(run=cmd_approve)

    reset = sub.add_parser("reset", help="forget everything learned")
    reset.set_defaults(run=cmd_reset)
    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except (models.ModelError, fix.FixError) as error:
        raise SystemExit(str(error))


if __name__ == "__main__":
    main()
