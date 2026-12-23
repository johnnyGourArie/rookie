"""python -m rookie <command>. Run with --help for the list."""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from . import (ask, chart, check, config, console, drill, fix, gate, home_voice, models, pulls, replay,
               scenarios, shadow, skills, swap, voice)
from .loop import GREETING, Call
from .memory import Memory
from .tools import REASONS, Account, total
from .trace import BUDGET, Trace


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
    phone_call(settings, models.load(settings), find_customer(args.customer), config.SKILLS_DIR,
               quiet=args.quiet, review_after=not args.no_review)


def phone_call(settings, model, record: dict, skills_dir: Path, quiet: bool = False,
               review_after: bool = True, root: Path = config.ROOT) -> None:
    """One typed call. You are the customer, and afterwards the trainer."""
    policy = gate.Policy()
    ledger = gate.Ledger(policy, model.model)
    path = config.state_dir() / "traces" / f"{Trace().id}.jsonl"
    trace = Trace(path, lambda e: console.show(e, caller=False, detail=not quiet))
    call = Call(model, Account(record), gate.Gate(policy, ledger, terminal_approver),
                trace, skills_dir, settings)
    print(console.dim(f"You are {record['name']}. Your ID ends {record['id_last4']}. "
                      "Say 'bye' to hang up."))
    if all(ledger.level(s) == "watch" for s in policy.skills()):
        print(console.dim("Every skill is still at 'watch', so Rookie cannot change anything yet.\n"
                          "As the trainer you can allow it: python -m rookie levels set all ask_first"))
    print(f"\n{console.bold(console.green('Rookie:'))} {GREETING['en']}")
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
    call.wrap_up()
    account = call.account
    trace.log("call_end", actions=account.actions, reason=account.reason,
              handed_over=account.handed_over, violations=account.violations, at=time.time())
    cost = f"${trace.cost:.4f}" if trace.cost_known else "not priced"
    print(console.dim(f"\nAccount changes: {account.actions or 'none'} | call reason: "
                      f"{account.reason or 'not logged'} | cost: {cost} | log: {path}"))
    broken_line = any(e["kind"] == "error" for e in trace.events)     # not a mistake of Rookie's
    if review_after and not broken_line:
        review(trace.events, account, model.model, root)


def ask_line(prompt: str, default: str = "") -> str:
    try:
        return input(prompt).strip() or default
    except (EOFError, KeyboardInterrupt):
        return default


def review(events: list, account, model_name: str, root: Path = config.ROOT) -> None:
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
    case, lowered, blocked = fix.report_mistake(events, chosen, reason, handover, note, model_name,
                                                root)
    if blocked:
        print(console.yellow(f"Rookie tried to ({', '.join(blocked)}) and was not allowed. That is its "
                             "permission level, not its skill: python -m rookie levels"))
    if not case.problems:
        if not blocked:
            print("Tests grade account changes, not wording, and on that measure the call was "
                  "right.\nIf the words were wrong, edit the skill file.")
        return
    print(console.red(f"Recorded: {'; '.join(case.problems)}"))
    for change in lowered:
        print(console.yellow(f"  level: {change}"))
    if root == config.ROOT:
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
        last = data["done"] == data["total"]
        if last or sys.stdout.isatty():
            how = "with the change" if data["side"] == "after" else "as it was"
            print(f"\r  test calls {how}: {data['done']}/{data['total']}", end="\n" if last else "",
                  flush=True)
    elif kind == "rejected":
        print(console.red(f"  Not good enough: {data['why']}"))
    elif kind == "github" and sys.stdout.isatty():
        print(f"\r  waiting for the tests on GitHub: {data['done']}/{data['total']} done", end="", flush=True)


def pick_case(args, settings) -> fix.Case:
    """The live mistake the trainer reported, or else a failed call from the last drill."""
    if not args.case:
        case = fix.saved_mistake()
        if case:
            return case
    report = config.state_dir() / "drill.json"
    if not report.exists():
        raise SystemExit("Nothing to fix. Make a call (chat) or run the test calls (drill) first.")
    return fix.from_drill(json.loads(report.read_text(encoding="utf-8")),
                          config.state_dir() / "traces" / "drill", settings, args.case)


def cmd_fix(args) -> None:
    pulls.check_ready(pr=args.pr)
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    case = pick_case(args, settings)
    model = models.load(settings)
    print(f"Mistake {case.scenario.id} ({case.origin}): {'; '.join(case.problems)}")
    result = fix.repair(case, settings, model, caller_model(settings), progress=show_progress)
    if not result.ok:
        raise SystemExit(f"\nNo safe fix after {result.attempts} attempts. Nothing was changed. "
                         "To try another failed call: fix --case NAME, with a name from the drill.")
    record = pulls.publish(result, open_pr=args.pr)
    print("\n" + pulls.text(result))
    where = record["url"] or f"branch {record['branch']} (not pushed)"
    print(f"Waiting for your answer: {where}\n"
          '  python -m rookie approve\n  python -m rookie reject --why "..."')


def cmd_approve(args) -> None:
    record = pulls.approve(args.id, progress=show_progress)
    print(f"\nApproved {record['id']}: merged into {record['base']}. "
          f"Failed call to approved fix: {pulls.waiting_time(record)}.")


def cmd_reject(args) -> None:
    record = pulls.reject(args.id, args.why)
    print(f"Rejected {record['id']}. Nothing was changed.")
    if fix.saved_mistake():
        print("The mistake is still recorded. To let Rookie try again: python -m rookie fix")


def offer_commit(ask_first: bool) -> None:
    """Fixes are changes to what is committed, so offer to commit what was learned."""
    later = "Commit it before the first fix: git add skills tests && git commit -m 'What Rookie knows now'"
    if not pulls.learned():
        return
    if ask_first and ask_line("Commit what Rookie learned to git? [Y/n] ", "y").lower().startswith("y"):
        try:
            pulls.commit_learning()
            later = "Committed."
        except fix.FixError as error:
            later = f"{error}"
    print(console.dim(later))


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
        Memory(settings).remember(report.results, config.SKILLS_DIR)
    if args.split == "visible" and args.answers != "replay":
        # Repairs choose their call from this file, so a hidden call never goes in.
        (config.state_dir() / "drill.json").write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    if not args.answers and not args.regressions and args.split == "visible":
        ledger = gate.Ledger(gate.Policy(), model.model)
        for change in drill.update_levels(report, ledger):
            print(f"  level: {change}")
    if args.strict and report.passed < report.total:
        raise SystemExit(1)


def cmd_swap(args) -> None:
    """Every test again on another model: same skills, same callers."""
    ours = config.load(args.provider, args.model)
    provider, _, name = args.other.partition(":")
    theirs = config.load(provider, name or None)
    if (ours.provider, ours.model) == (theirs.provider, theirs.model):
        raise SystemExit(f"You already use {ours.model}. Name another provider or provider:model.")
    stand_in_warning(ours)
    calls = scenarios.suite("visible") + scenarios.suite("hidden") + scenarios.regressions()
    callers, reports = caller_model(ours), {}
    sides = [(s, models.load(s)) for s in (theirs, ours)]     # the newcomer first: its key may be bad
    for settings, model in sides:
        print(f"{len(calls)} test calls on {model.model}...", flush=True)
        report = drill.run(calls, model, config.SKILLS_DIR, settings, callers,
                           traces="swap-" + re.sub(r"[^\w.-]", "-", settings.model))
        same_callers = dataclasses.replace(settings, customer_model=ours.customer_model)
        Memory(same_callers).remember(report.results, config.SKILLS_DIR)
        reports[settings.provider, settings.model] = report
    result = swap.table(reports[ours.provider, ours.model], reports[theirs.provider, theirs.model])
    print("\n" + result)
    folder = results_folder("standin" in (ours.provider, theirs.provider))
    (folder / "swap.md").write_text(
        f"# The same calls on two models\n\n{len(calls)} test calls with the same skills and the same "
        f"callers, played by {ours.customer_model}. {datetime.date.today():%d %b %Y}, effort {ours.effort}."
        f"\n\n{result}\n", encoding="utf-8")
    print(f"\nSaved: {folder / 'swap.md'}")


def results_folder(stand_in: bool) -> Path:
    """Real results are kept in the repo. The stand-in's never overwrite them."""
    folder = (config.state_dir() if stand_in else config.ROOT) / "results"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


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
    """The hidden calls with each step of knowledge, and a chart of the three scores."""
    findings_file = config.state_dir() / "findings.json"
    if not findings_file.exists():
        raise SystemExit("Nothing learned yet. Run: python -m rookie learn")
    findings = json.loads(findings_file.read_text(encoding="utf-8"))
    calls, runs = scenarios.suite("hidden"), {}
    # Its own file, so that each comparison starts fresh, unless the last one broke off.
    memory = Memory(settings, "compare.json")
    with tempfile.TemporaryDirectory() as folder:
        versions = drill.build_versions(Path(folder), findings, ask.load())
        for name, label in drill.KNOWLEDGE:
            report = drill.run(calls, model, versions[name], settings, callers, traces=name, memory=memory)
            Memory(settings).remember([r for r in report.results if r.trace], versions[name])
            print(f"\n{label}:\n{report.text()}")
            runs[name] = report.to_dict()
    steps = drill.by_step(runs)
    rows = [(stage["label"], stage["passed"] - stage["taught"], stage["taught"]) for stage in steps["stages"]]
    print(f"\n{steps['taught']} of these calls need something the handbook doesn't say. Of those it got "
          f"{', '.join(str(row[2]) for row in rows[:-1])} and {rows[-1][2]} right.")
    results = results_folder(settings.provider == "standin")
    (results / "scores.json").write_text(json.dumps(runs, indent=2, ensure_ascii=False), "utf-8")
    memory.path.unlink()
    subtitle = (f"{len(calls)} hidden test calls, graded by account changes. "
                f"Model: {model.model}, {datetime.date.today():%d %b %Y}.")
    (results / "scores.svg").write_text(
        chart.svg(rows, len(calls), subtitle, settings.provider == "standin", steps["taught"]), "utf-8")
    print(f"\nChart: {results / 'scores.svg'}")


def show_findings(findings: list) -> None:
    headings = {"copy": "Copy", "dont_copy": "Don't copy", "ask": "Ask a person"}
    for verdict, heading in headings.items():
        print(console.bold(f"\n{heading}"))
        for f in (f for f in findings if f["verdict"] == verdict):
            print(f"  [{f['skill']}] {f['rule']}")
            print(console.dim(f"      {f['evidence']} Seen in {len(f['calls'])} calls: {', '.join(f['calls'])}"))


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
    findings, dropped, result = shadow.study(model, config.SKILLS_DIR, lambda text: print(f"{text}..."))
    show_findings(findings)
    if dropped:
        print(console.dim(f"\nDropped {len(dropped)} finding(s): fewer than {shadow.ENOUGH_CALLS} real calls behind them."))
    print(f"\nAnswer key: found {result['found']} of {result['total']} planted habits, "
          f"copied {result['copied_bad_habits']} bad ones.")
    for row in result["rows"]:
        mark = "ok" if row["verdict"] == row["expected"] else "DIFFERS"
        print(console.dim(f"  {row['habit']:16} expected {row['expected']:9} "
                          f"got {row['verdict'] or 'nothing':9} {mark}"))
    answers = ask.interview(findings, scripted_answer if args.auto else typed_answer(model))
    ask.save(answers)
    ask.apply(answers, config.SKILLS_DIR)
    print(f"\nSaved to skills/. Rookie now knows {count_rules()} rules; each names its source.")
    offer_commit(ask_first=not args.auto)


def count_rules() -> int:
    return sum(len(s.rules) for s in skills.load_all(config.SKILLS_DIR).values())


def private_copy() -> Path:
    """A Rookie of your own under state/train, on its first day. Nothing in the repo changes."""
    root = config.state_dir() / "train"
    os.environ["ROOKIE_STATE"] = str(root)          # levels, answers and traces stay in there too
    skills.copy_folder(config.DAY_ONE_DIR, root / "skills")
    names = ("levels.json", "mistake.json", "findings.json", "answers.json")
    for old in [*(root / name for name in names), *root.glob("tests/regressions/R*.json")]:
        old.unlink(missing_ok=True)
    return root


def cmd_train(args) -> None:
    """Your turn: you are the trainer."""
    root = private_copy()
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    if args.screen:
        from .screen import server
        ledger = gate.Ledger(gate.Policy(), settings.model)
        for skill in ledger.data:
            ledger.set(skill, "ask_first")
        server.serve(args.provider, args.model, args.port, open_browser=True, root=root)
        return
    model = models.load(settings)
    skills_dir = root / "skills"
    print(console.bold("\nYou are the trainer. Rookie starts today."))
    print(f"It is reading the handbook and {len(shadow.call_ids())} recorded calls with "
          f"{model.model}...")
    findings, _, _ = shadow.study(model, skills_dir, lambda text: print(f"{text}..."))
    show_findings(findings)
    print(console.bold(f"\nBefore its first call it has {len(ask.pick(findings))} questions for you."))
    answers = ask.interview(findings, typed_answer(model))
    ask.save(answers)
    ask.apply(answers, skills_dir)
    policy = gate.Policy()
    if ask_line(console.bold("\nMay Rookie change accounts if you approve each change? [Y/n] "),
                "y").lower().startswith("y"):
        ledger = gate.Ledger(policy, model.model)
        for skill in policy.skills():
            ledger.set(skill, "ask_first")

    everyone = customers()
    while True:
        print(console.bold("\nNow call it, and try to break it. Who is calling?"))
        for number, c in enumerate(everyone, 1):
            before, now = c["bills"][-2:]
            print(f"  {number} {c['name']:14} bill ₪{total(before)} -> ₪{total(now)}")
        choice = ask_line(f"1-{len(everyone)}, or Enter to stop: ")
        if not choice.isdigit() or not 1 <= int(choice) <= len(everyone):
            return
        phone_call(settings, model, everyone[int(choice) - 1], skills_dir, root=root)
        repair_here(settings, model, root)


def repair_here(settings, model, root: Path) -> None:
    case = fix.saved_mistake(root)
    if case is None:
        return
    (config.state_dir() / "mistake.json").unlink()
    if not ask_line(console.bold("Let Rookie fix it now? [Y/n] "), "y").lower().startswith("y"):
        return
    while True:
        result = fix.repair(case, settings, model, caller_model(settings), root=root,
                            progress=show_progress)
        if not result.ok:
            print(f"No safe fix after {result.attempts} attempts. Nothing was changed.")
            return
        print("\n" + pulls.text(result))
        if ask_line(console.bold("Approve this change? [y/N] ")).lower().startswith("y"):
            break
        why = ask_line("Why not? Rookie will try again. (Enter to leave it as it was) ")
        if not why:
            return
        case.tried.append(fix.not_this(case.failed_at, result.change(), "trainer", why))
    fix.apply_here(result, root)
    skill = result.proposal["skill"]
    ledger = gate.Ledger(gate.Policy(), model.model)
    if (skill in ledger.data and ledger.level(skill) in ("watch", "suggest")
            and ask_line(console.bold(f"May it act on {skill} again, with your yes each time? [Y/n] "),
                         "y").lower().startswith("y")):
        ledger.set(skill, "ask_first")
    print("Approved. Call again and see.")


def cmd_replay(args) -> None:
    replay.play(args.file or replay.DEMO, args.fast)


def cmd_record_demo(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    path = Path(args.out) if args.out else replay.DEMO
    count = replay.record(models.load(settings), settings, find_customer("050-000-0001"), path)
    print(f"Saved {count} events to {path}.")


def cmd_screen(args) -> None:
    from .screen import server
    server.serve(args.provider, args.model, args.port, args.open)


def cmd_tour(args) -> None:
    from .screen import pages
    if args.save:
        count = pages.save(Path(args.save), args.address)
        print(f"Saved Rookie's first day as {count} files in {args.save}. Any web server can show it.")
    else:
        pages.play(args.port, not args.no_browser)


def cmd_check(args) -> None:
    if not check.run(config.load(args.provider, args.model)):
        raise SystemExit(1)


def cmd_voice(args) -> None:
    """Get the free voice, if it isn't here yet, and hear it."""
    config.load_dotenv()
    if args.compare:
        voice.compare(config.state_dir() / "voices")
        return
    if not home_voice.installed():
        raise SystemExit(f"""Rookie can have a natural voice that is free, needs no key and stays on this computer.
It takes two steps:

  python3 -m pip install "{home_voice.ENGINE}"
  python3 -m rookie voice""")
    if not home_voice.ready():
        print(f"Getting Rookie's voice: Kokoro, an open model. {home_voice.SIZE // 1_000_000} MB, once.")
        try:
            home_voice.download(show_download)
        except OSError as error:
            raise SystemExit(f"\nThat did not work: {error}. Try again, or go on without: then the browser speaks.")
    path = config.state_dir() / "hello.wav"
    path.write_bytes(voice.speak(args.say or f"{GREETING['en']} It's my first week, so please be patient with me.",
                                 "kokoro")[0])
    print(f"This is what it sounds like: {path}\nIt speaks by itself from now on: python3 -m rookie screen")
    home_voice.play(path)


def show_download(done: int, size: int) -> None:
    if sys.stdout.isatty():
        print(f"\r  {done // 1_000_000} of {size // 1_000_000} MB" + ("\n  Unpacking..." if done == size else ""),
              end="\n" if done == size else "", flush=True)


def cmd_reset(args) -> None:
    skills.copy_folder(config.DAY_ONE_DIR, config.SKILLS_DIR)
    shadow.forget_answers(config.SKILLS_DIR)
    for name in ("levels.json", "findings.json", "answers.json", "mistake.json",
                 "results-cache.json", "drill.json", "compare.json"):
        (config.state_dir() / name).unlink(missing_ok=True)
    print("Rookie is back to its first day: handbook skills only, every level at 'watch'.")
    if scenarios.regressions():
        print("The tests from fixed mistakes are still in tests/regressions. Learning again brings "
              "their rules back.")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--provider", choices=list(config.DEFAULT_MODELS),
                        help="anthropic (default), openai, local (a free model on your own computer), "
                             "or standin (scripted, for tests)")
    common.add_argument("--model", help="model name, if not the provider's default")

    parser = argparse.ArgumentParser(prog="python -m rookie", description="Rookie, a new phone agent.")
    sub = parser.add_subparsers(dest="command", required=True)

    chat = sub.add_parser("chat", parents=[common], help="call Rookie by typing")
    chat.add_argument("--customer", default="050-000-0001", help="the number you are calling from")
    chat.add_argument("--quiet", action="store_true", help="show only the conversation")
    chat.add_argument("--no-review", action="store_true", help="don't ask if the call went well")
    chat.set_defaults(run=cmd_chat)

    tour = sub.add_parser("tour", help="watch Rookie's first day in the browser, no API key needed")
    tour.add_argument("--port", type=int, default=8322)
    tour.add_argument("--no-browser", action="store_true", help="don't open the browser")
    tour.add_argument("--save", metavar="FOLDER", help="save it as a folder of files, for a web server")
    tour.add_argument("--address", default="", help="with --save: where it will be, so that a shared link shows a picture")
    tour.set_defaults(run=cmd_tour)

    play = sub.add_parser("replay", help="play a saved session in the terminal, no API key needed")
    play.add_argument("file", nargs="?", help="a recording or a call log")
    play.add_argument("--fast", action="store_true", help="without pauses")
    play.set_defaults(run=cmd_replay)

    ready = sub.add_parser("check", parents=[common], help="are the keys, GitHub and the voices ready?")
    ready.set_defaults(run=cmd_check)

    train = sub.add_parser("train", parents=[common], help="your turn: teach Rookie, then break it")
    train.add_argument("--screen", action="store_true", help="in the browser, where you can also talk")
    train.add_argument("--port", type=int, default=8321)
    train.set_defaults(run=cmd_train)

    record = sub.add_parser("record-demo", parents=[common], help="save a new session for replay")
    record.add_argument("--out")
    record.set_defaults(run=cmd_record_demo)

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
                           help="handbook vs. calls vs. the trainer's answers, with a chart")
    drill_cmd.set_defaults(run=cmd_drill)

    swap_cmd = sub.add_parser("swap", parents=[common], help="every test again on another model")
    swap_cmd.add_argument("other", help="a provider, or provider:model, such as openai "
                                        "or anthropic:claude-sonnet-5-6")
    swap_cmd.set_defaults(run=cmd_swap)

    exam = sub.add_parser("exam", parents=[common], help="35 test calls on one skill")
    exam.add_argument("skill")
    exam.add_argument("--calls", type=int, default=35)
    exam.set_defaults(run=cmd_exam)

    learn = sub.add_parser("learn", parents=[common], help="start from the handbook, read the calls, ask up to three questions")
    learn.add_argument("--auto", action="store_true", help="answer from the answer key")
    learn.set_defaults(run=cmd_learn)

    fix_cmd = sub.add_parser("fix", parents=[common],
                             help="turn a mistake into a test, change one skill, ask for approval")
    fix_cmd.add_argument("--case", help="a failed test call from the last drill")
    fix_cmd.add_argument("--pr", action="store_true", help="push the branch and open a pull request")
    fix_cmd.set_defaults(run=cmd_fix)

    approve = sub.add_parser("approve", help="yes to the fix that is waiting: merge it")
    approve.add_argument("id", nargs="?")
    approve.set_defaults(run=cmd_approve)

    reject = sub.add_parser("reject", help="no to the fix that is waiting")
    reject.add_argument("id", nargs="?")
    reject.add_argument("--why", default="", help="Rookie reads this before it tries again")
    reject.set_defaults(run=cmd_reject)

    screen = sub.add_parser("screen", parents=[common], help="the page the video shows: calls, voice")
    screen.add_argument("--port", type=int, default=8321)
    screen.add_argument("--open", action="store_true", help="open the browser")
    screen.set_defaults(run=cmd_screen)

    speech = sub.add_parser("voice", help="a natural voice for live calls, free and on this computer")
    speech.add_argument("--say", metavar="WORDS", help="what to say")
    speech.add_argument("--compare", action="store_true", help="one Hebrew sentence from each speech service you have a key for")
    speech.set_defaults(run=cmd_voice)

    reset = sub.add_parser("reset", help="forget everything learned")
    reset.set_defaults(run=cmd_reset)
    return parser


def main(argv=None) -> None:
    for stream in (sys.stdout, sys.stderr):      # Windows may default to an alphabet without ₪ or Hebrew
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except (models.ModelError, fix.FixError, voice.VoiceError) as error:
        raise SystemExit(str(error))
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("\nStopped.")
    except BrokenPipeError:                      # piped into head, or a pager that was closed
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    finally:
        if BUDGET.spent:
            print(console.dim(f"This run cost ${BUDGET.spent:.2f} in all "
                              f"(it stops at ${BUDGET.limit:.2f})."), file=sys.stderr)


if __name__ == "__main__":
    main()
