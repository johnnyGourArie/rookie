"""The command line. `python3 -m rookie` says what there is to do."""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import difflib
import os
import re
import sys
import tempfile
from pathlib import Path

from . import (ask, chart, check, config, console, drill, fix, gate, home_voice, models, pulls, replay,
               scenarios, shadow, skills, swap, terminal, voice, words)
from .config import COMMAND, PYTHON, Trouble
from .console import blue, bold, dim, green, out, red, yellow
from .lines import GREETING
from .memory import Memory
from .tools import customers
from .trace import BUDGET

LEARNED = ("levels.json", "findings.json", "answers.json", "corrections.json")       # what teaching it leaves behind

# Every command, in the order in which a visitor needs them.
COMMANDS = {
    "Watch it. No key needed": {
        "tour": "its first day at work, in your browser, with sound",
        "replay": "a short version of it, here in the terminal",
    },
    "Call it and teach it": {
        "check": "what is ready, and what is still missing",
        "train": "you are its trainer, from the first morning on. Opens your browser",
        "voice": "a natural voice for live calls, free and on this computer",
    },
    "Work with the Rookie in this folder": {
        "learn": "it reads the handbook and 60 calls, then asks up to three questions",
        "screen": "its page: call it, correct it, let it repair itself",
        "chat": "one typed call",
        "levels": "what each skill may do without asking",
    },
    "Test it": {
        "drill": "test calls with made-up customers, graded by what changed on the account",
        "exam": "35 test calls on one skill, enough to earn “alone”",
        "swap": "the same test calls on another model, side by side",
    },
    "Repair a mistake": {
        "fix": "it changes one skill, tests the change and asks for your yes",
        "approve": "yes to the repair that is waiting",
        "reject": "no, and why",
    },
    "Start over": {
        "reset": "forget everything it learned",
        "record-demo": "record a new session for replay",
    },
}
ABOUT = {name: about for group in COMMANDS.values() for name, about in group.items()}


def welcome() -> None:
    out()
    console.welcome("", bold("Rookie"), "A phone agent on its first day at work.",
                    dim("It reads the handbook, asks before it copies people,"), dim("and repairs its own mistakes."))
    for group in list(COMMANDS)[:2]:
        console.title(group)
        for name, about in COMMANDS[group].items():
            console.command(name, about, 10)
    out(f"\n  All commands:  {bold(COMMAND + ' --help')}\n")


def overview() -> None:
    out(f"\n  {bold(COMMAND)} <command> [options]")
    for group, commands in COMMANDS.items():
        console.title(group)
        for name, about in commands.items():
            out(f"    {bold(f'{name:<14}')}{about}")
    out(f"\n  The options of one command:  {COMMAND} drill --help\n")


# ------------------------------------------------------------ watch

def cmd_tour(args) -> None:
    from .screen import pages
    if args.save:
        count = pages.save(Path(args.save), args.address)
        out(f"  {green('✓')} Rookie's first day is now {count} files in {args.save}. Any web server can show it.")
    else:
        pages.play(args.port, not args.no_browser)


def cmd_replay(args) -> None:
    replay.play(args.file or replay.DEMO, args.fast)


# ------------------------------------------------------------ call and teach

def cmd_check(args) -> None:
    if not check.run(config.load(args.provider, args.model)):
        raise SystemExit(1)


def cmd_screen(args) -> None:
    from .screen import server
    server.serve(args.provider, args.model, args.port, not args.no_browser)


def cmd_train(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    if args.typed:
        model = models.load(settings)
        terminal.train(settings, model, *private_copy())
        return
    from .screen import server
    root, taught = private_copy()
    if not taught:
        ledger = gate.Ledger(gate.Policy(), settings.model)
        for skill in ledger.data:
            ledger.set(skill, "ask_first")
    server.serve(args.provider, args.model, args.port, not args.no_browser, root)


def private_copy() -> tuple[Path, bool]:
    """A Rookie of your own under state/train, on its first day. Nothing in the repo changes.
    One that you taught before is never thrown away. Returns (folder, do you go on with that one?)."""
    root = config.state_dir() / "train"
    taught = (root / "findings.json").exists()
    if taught and not console.yes("You taught a Rookie here before. Go on with that one?"):
        aside = root.with_name(f"train-{datetime.datetime.now():%Y%m%d-%H%M%S}")
        root.rename(aside)
        out(dim(f"  It has moved to {aside}."))
        taught = False
    os.environ["ROOKIE_STATE"] = str(root)          # levels, answers and traces stay in there too
    if not taught:
        skills.copy_folder(config.DAY_ONE_DIR, root / "skills")
        for name in (*LEARNED, "mistake.json"):
            (root / name).unlink(missing_ok=True)
    return root, taught


def cmd_chat(args) -> None:
    settings = config.load(args.provider, args.model)
    caller = next((customer for customer in customers() if customer["phone"] == args.customer), None)
    if caller is None:
        raise Trouble(f"No customer has the number {args.customer}. They are in world/customers.json.")
    terminal.phone_call(settings, models.load(settings), caller, config.SKILLS_DIR,
                        quiet=args.quiet, review_after=not args.no_review)


def cmd_voice(args) -> None:
    """Get the free voice, if it isn't here yet, and hear it."""
    config.load_dotenv()
    if args.compare:
        terminal.compare_voices(config.state_dir() / "voices")
        return
    if not home_voice.fits():
        this, newest = (".".join(str(number) for number in python[:2])
                        for python in (sys.version_info, home_voice.NEWEST_PYTHON))
        raise Trouble(f"This is Python {this}, and the free voice needs {newest} or older. "
                      "All the rest works here too, and your browser speaks.")
    if not home_voice.installed():
        console.title("A natural voice for Rookie", "Free, without a key, and nothing you say leaves this computer. "
                      "It takes two steps:")
        install = f'{PYTHON} -m pip install "{home_voice.ENGINE}"'
        out(f"\n    {bold(install)}")
        out(f"    {bold(f'{COMMAND} voice')}\n")
        raise SystemExit(1)
    if not home_voice.ready():
        console.title("Getting Rookie's voice", f"Kokoro, an open model. {home_voice.SIZE // 1_000_000} MB, once.")
        try:
            with console.busy("Downloading") as line:
                def progress(done, size):
                    line.text = f"{done // 1_000_000} of {size // 1_000_000} MB" if done < size else "Unpacking"
                home_voice.download(progress)
        except OSError as error:
            raise Trouble(f"That did not work: {error}. "
                          "Try again, or go on without it: then your browser speaks.") from error
    path = config.state_dir() / "hello.wav"
    with console.busy("Taking a breath"):
        path.write_bytes(voice.speak(args.say or f"{GREETING['en']} It's my first week, so please be patient with me.",
                                     "kokoro")[0])
    out(f"  {green('✓')} Rookie has its voice. Listen: {path}")
    out(f"    From now on it speaks by itself:  {bold(COMMAND + ' screen')}")
    home_voice.play(path)


# ------------------------------------------------------------ behind it

def cmd_learn(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    model, unsaved = models.load(settings), pulls.learned()
    out()
    findings, dropped, result = terminal.study(model, config.SKILLS_DIR)
    tell_where_the_old_rules_are(unsaved)
    terminal.show_findings(findings)
    if dropped:
        out()
        console.paragraph(f"Left out {len(dropped)} more, with fewer than {shadow.ENOUGH_CALLS} real calls "
                          "behind them.", color=dim)
    terminal.show_score(result)
    answers = ask.interview(findings, terminal.scripted_answer if args.auto else terminal.typed_answer(model))
    ask.save(answers)
    ask.apply(answers, config.SKILLS_DIR)
    rules = sum(len(skill.rules) for skill in skills.load_all(config.SKILLS_DIR).values())
    out(f"\n  {green('✓')} Rookie now knows {rules} rules. They are in skills/, and each names its source.")
    offer_commit(ask_first=not args.auto)


def tell_where_the_old_rules_are(unsaved: bool) -> None:
    """Git has every rule that was committed. The others would be lost."""
    if unsaved:
        console.paragraph(f"What it knew before was not in git yet. In case you want it back: {shadow.before()}",
                          color=dim)


def offer_commit(ask_first: bool) -> None:
    """Repairs are changes to what is committed, so offer to commit what was learned."""
    if not pulls.learned():
        return
    later = "Commit this before the first repair:  git add skills tests && git commit -m 'What Rookie knows now'"
    if ask_first and console.yes("Commit what Rookie learned to git?"):
        try:
            pulls.commit_learning()
            later = "Committed."
        except fix.FixError as error:
            later = f"{error}"
    out(console.message(later, 4))


def stand_in_warning(settings) -> None:
    if settings.provider == "standin":
        console.paragraph("This is the stand-in, a scripted model for tests. These numbers measure nothing real.",
                          color=yellow)


def cmd_drill(args) -> None:
    if args.answers == "replay":
        meta = models.saved_meta()
        if meta is None:
            if args.if_saved:
                out("  No saved answers yet, so nothing to replay.")
                return
            raise Trouble(f"There are no saved answers. Record some first:  {COMMAND} drill --answers record")
        settings = config.load(meta["provider"], meta["model"])
    else:
        settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    model = models.load(settings, answers=args.answers)
    callers = terminal.caller_model(settings, args.answers)
    if args.answers == "record":                 # only now: without a model the old answers stay
        models.start_recording(settings)
    calls = scenarios.suite(args.split, args.per_kind)
    if args.regressions:
        calls = scenarios.regressions()
        if not calls:
            out("  No mistakes have become tests yet.")
            return
    if not args.regressions:
        tell_what_is_left_out()
    if args.compare:
        compare(model, settings, callers)
        return
    report = terminal.run_calls(calls, model, config.SKILLS_DIR, settings, callers, keep=not args.answers)
    terminal.show_report(report)
    if args.answers == "record":                 # these are never half a run: every answer has to be new
        Memory(settings).remember(report.results, config.SKILLS_DIR)
    practice = args.split == "visible" and not args.regressions
    if args.split == "visible" and args.answers != "replay":
        # Repairs choose their call from this file, so a hidden call never goes in.
        config.write_json(config.state_dir() / "drill.json", report.to_dict())
    if practice and not args.answers:
        ledger = gate.Ledger(gate.Policy(), model.model)
        terminal.show_levels_changed(drill.update_levels(report, ledger))
        if report.failures():
            out(f"\n  To let it repair one of these:  {bold(COMMAND + ' fix')}")
    if args.strict and report.passed < report.total:
        raise SystemExit(1)


def tell_what_is_left_out() -> None:
    if scenarios.left_out():
        console.paragraph(scenarios.left_out(), color=yellow)


def compare(model, settings, callers) -> None:
    """The hidden calls with each step of knowledge, and a chart of the three scores."""
    findings = shadow.load()
    if findings is None:
        raise Trouble(f"Rookie has not learned anything yet. First:  {COMMAND} learn")
    calls, runs = scenarios.suite("hidden"), {}
    # Its own file, so that each comparison starts fresh, unless the last one broke off.
    memory = Memory(settings, "compare.json")
    with tempfile.TemporaryDirectory() as folder:
        versions = drill.build_versions(Path(folder), findings, ask.load())
        for name, label in drill.KNOWLEDGE:
            console.title(label)
            report = terminal.run_calls(calls, model, versions[name], settings, callers, traces=name, memory=memory)
            Memory(settings).remember([r for r in report.results if r.trace], versions[name])
            terminal.show_report(report)
            runs[name] = report.to_dict()
    steps = drill.by_step(runs)
    rows = [(stage["label"], stage["passed"] - stage["taught"], stage["taught"]) for stage in steps["stages"]]
    console.title("What each step was worth")
    for label, everyday, taught in rows:
        right = everyday + taught
        bar = blue("█" * everyday) + yellow("█" * taught) + dim("░" * (len(calls) - right))
        out(f"    {label:<24} {bar}  {right} of {len(calls)}")
    out(f"\n    {blue('█')} everyday calls    {yellow('█')} calls that need something the handbook doesn't say")
    results = results_folder(settings.provider == "standin")
    config.write_json(results / "scores.json", runs)
    memory.path.unlink()
    subtitle = (f"{len(calls)} hidden test calls, graded by account changes. "
                f"Model: {model.model}, {datetime.date.today():%d %b %Y}.")
    (results / "scores.svg").write_text(
        chart.svg(rows, len(calls), subtitle, settings.provider == "standin", steps["taught"]), "utf-8")
    out(f"\n  {green('✓')} The chart: {results / 'scores.svg'}")


def results_folder(stand_in: bool) -> Path:
    """Real results are kept in the repo. The stand-in's never overwrite them."""
    folder = (config.state_dir() if stand_in else config.ROOT) / "results"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def cmd_exam(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    model = models.load(settings)
    calls = scenarios.exam(args.skill, args.calls)
    callers = terminal.caller_model(settings)
    report = terminal.run_calls(calls, model, config.SKILLS_DIR, settings, callers, traces="exam")
    terminal.show_report(report)
    ledger = gate.Ledger(gate.Policy(), model.model)
    drill.update_levels(report, ledger)
    out(f"\n  {bold(args.skill)} is now at “{ledger.level(args.skill).replace('_', ' ')}”, with "
        f"{ledger.data[args.skill]['streak']} different clean calls in a row.")


def cmd_levels(args) -> None:
    policy = gate.Policy()
    ledger = gate.Ledger(policy)
    if args.change:
        if len(args.change) != 3 or args.change[0] != "set" or args.change[2] not in gate.LEVELS:
            raise Trouble(f"Like this:  {COMMAND} levels set <skill or all> <{' | '.join(gate.LEVELS)}>")
        _, skill, level = args.change
        for name in policy.skills() if skill == "all" else [skill]:
            if name not in policy.skills():
                raise Trouble(f"There is no such skill. These can change accounts: {', '.join(policy.skills())}")
            ledger.set(name, level)
    console.title("What each skill may do", "watch: say what it would do.  suggest: tell the trainer.  "
                  "ask first: with your yes.  alone: earned.")
    out()
    colors = {"watch": dim, "suggest": dim, "ask_first": yellow, "alone": green}
    for name in policy.skills():
        row, level = ledger.data[name], ledger.level(name)
        higher = gate.LEVELS[gate.LEVELS.index(level) + 1:][:1]
        by = f"{row['streak']} clean calls in a row" + "".join(f", {policy.needed[up]} for “{up}”" for up in higher)
        by = f"you decided this{f', {by}' if row['streak'] else ''}" if row.get("set_by_trainer") else by
        out(f"    {name:<14}{colors[level](f'{level:<12}'.replace('_', ' '))}{dim(by.replace('_', ' '))}")
    out()


def cmd_swap(args) -> None:
    """Every test again on another model: same skills, same callers."""
    ours = config.load(args.provider, args.model)
    provider, _, name = args.other.partition(":")
    theirs = config.load(provider, name or None)
    if (ours.provider, ours.model) == (theirs.provider, theirs.model):
        raise Trouble(f"You already use {ours.model}. Name another provider, or provider:model.")
    stand_in_warning(ours)
    calls = scenarios.suite("visible") + scenarios.suite("hidden") + scenarios.regressions()
    tell_what_is_left_out()
    callers, reports = terminal.caller_model(ours), {}
    sides = [(s, models.load(s)) for s in (theirs, ours)]     # the newcomer first: its key may be bad
    for settings, model in sides:
        same_callers = dataclasses.replace(settings, customer_model=ours.customer_model)
        memory = Memory(same_callers, "swap.json")       # one file for both, so that it goes on where it broke off
        reports[settings.provider, settings.model] = terminal.run_calls(
            calls, model, config.SKILLS_DIR, same_callers, callers, memory,
            traces="swap-" + re.sub(r"[^\w.-]", "-", settings.model))
        Memory(same_callers).take_over(memory)
    memory.path.unlink()
    pair = reports[ours.provider, ours.model], reports[theirs.provider, theirs.model]
    console.table("The same calls on two models", swap.rows(*pair))
    out()
    for line in swap.difference(*pair):
        console.paragraph(line)
    folder = results_folder("standin" in (ours.provider, theirs.provider))
    (folder / "swap.md").write_text(
        f"# The same calls on two models\n\n{len(calls)} test calls with the same skills and the same "
        f"callers, played by {ours.customer_model}. {datetime.date.today():%d %b %Y}, effort {ours.effort}."
        f"\n\n{swap.markdown(*pair)}\n", encoding="utf-8")
    out(f"\n  {green('✓')} Saved: {folder / 'swap.md'}")


# ------------------------------------------------------------ repair

def pick_case(args, settings) -> fix.Case:
    """The live mistake the trainer reported, or else a failed call from the last drill."""
    if not args.case:
        case = fix.saved_mistake()
        if case:
            return case
    report = config.read_json(config.state_dir() / "drill.json", dict)
    if report is None:
        raise Trouble(f"There is nothing to repair yet. Make a call first, or run the test calls:  {COMMAND} drill")
    return fix.from_drill(report, config.state_dir() / "traces" / "drill", settings, args.case)


def cmd_fix(args) -> None:
    waiting = pulls.pending()
    if args.pr and waiting and not waiting[-1]["number"]:           # it was proved before, but is not on GitHub yet
        pulls.check_github()
        it_waits(pulls.put_on_github(waiting[-1]))
        return
    pulls.check_ready(pr=args.pr)
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    case = pick_case(args, settings)
    model = models.load(settings)
    console.title("What went wrong", f"Mistake {case.scenario.id}, from {case.origin}")
    for problem in case.problems:
        console.entry(red("✗"), words.problem(problem), left=2)
    progress = terminal.Progress()
    try:
        result = fix.repair(case, settings, model, terminal.caller_model(settings), progress=progress)
    finally:
        progress.done()
    if not result.ok:
        raise Trouble(f"No safe repair after {result.attempts} attempts. Nothing was changed. "
                      f"To try another failed call, take its name from the drill:  {COMMAND} fix --case NAME")
    record = pulls.publish(result, open_pr=args.pr)
    terminal.show_repair(result)
    it_waits(record)


def it_waits(record: dict) -> None:
    console.title("It waits for your answer", record["url"] or f"on the branch {record['branch']}, not on GitHub")
    if record.get("problem"):
        out(console.message(record["problem"], 4))
    out(f"    {bold(COMMAND + ' approve')}")
    out(f"    {bold(COMMAND + ' reject --why ' + chr(34) + '...' + chr(34))}")


def cmd_approve(args) -> None:
    progress = terminal.Progress()
    try:
        record = pulls.approve(args.id, progress=progress)
    finally:
        progress.done()
    out(f"  {green('✓')} Approved {record['id']}, and merged into {record['base']}. "
        f"From the failed call to this moment: {pulls.waiting_time(record)}.")


def cmd_reject(args) -> None:
    record = pulls.reject(args.id, args.why)
    out(f"  Rejected {record['id']}. Nothing was changed.")
    if fix.saved_mistake():
        out(f"  The mistake is still on record. To let Rookie try again:  {bold(COMMAND + ' fix')}")


# ------------------------------------------------------------ start over

def cmd_reset(args) -> None:
    unsaved = pulls.learned()
    shadow.start_from_the_handbook(config.SKILLS_DIR)
    for name in (*LEARNED, "mistake.json", "results-cache.json", "drill.json", "compare.json", "swap.json",
                 "unfinished.json"):
        (config.state_dir() / name).unlink(missing_ok=True)
    out(f"  {green('✓')} It is Rookie's first morning again: it knows the handbook, and may only watch.")
    tell_where_the_old_rules_are(unsaved)
    if scenarios.regressions():
        console.paragraph("The tests from repaired mistakes are still in tests/regressions. When it learns again, "
                          "their rules come back.", 4, dim)


def cmd_record_demo(args) -> None:
    settings = config.load(args.provider, args.model)
    stand_in_warning(settings)
    # The real recording is part of the repo. The stand-in's never overwrites it.
    path = config.state_dir() / "demo.jsonl" if settings.provider == "standin" else replay.DEMO
    path = Path(args.out) if args.out else path
    with console.busy("Recording"):
        count = replay.record(models.load(settings), settings, customers()[0], path)
    out(f"  {green('✓')} {count} events in {path}")
    if path != replay.DEMO:
        out(console.message(f"To play it:  {COMMAND} replay {path}", 4))


# ------------------------------------------------------------ what was typed

def number(least: int, most: int):
    """A whole number between these two. Anything else is refused before the command starts."""
    def read(text: str) -> int:
        if not (text.isascii() and text.isdigit() and least <= int(text) <= most):
            raise argparse.ArgumentTypeError(f"{text} is not a whole number from {least} to {most}")
        return int(text)
    return read


def build_parser() -> argparse.ArgumentParser:
    port, calls = number(0, 65535), number(1, 1000)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--provider", choices=list(config.DEFAULT_MODELS),
                        help="anthropic (the default), openai, local (a free model on this computer) "
                             "or standin (a script, for tests)")
    common.add_argument("--model", help="another model than the provider's default")

    parser = argparse.ArgumentParser(prog=COMMAND)
    sub = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    def command(name: str, run, model: bool = False):
        about = f"{ABOUT[name][0].upper()}{ABOUT[name][1:]}."
        new = sub.add_parser(name, parents=[common] if model else [], description=about)
        new.set_defaults(run=run)
        return new

    tour = command("tour", cmd_tour)
    tour.add_argument("--port", type=port, default=8322)
    tour.add_argument("--no-browser", action="store_true", help="don't open the browser")
    tour.add_argument("--save", metavar="FOLDER", help="save it as a folder of files, for a web server")
    tour.add_argument("--address", default="",
                      help="with --save: where it will be, so that a shared link shows a picture")
    play = command("replay", cmd_replay)
    play.add_argument("file", nargs="?", help="another recording, or the log of a call")
    play.add_argument("--fast", action="store_true", help="without pauses")

    command("check", cmd_check, model=True)
    screen = command("screen", cmd_screen, model=True)
    screen.add_argument("--port", type=port, default=8321)
    screen.add_argument("--no-browser", action="store_true", help="don't open the browser")
    train = command("train", cmd_train, model=True)
    train.add_argument("--typed", action="store_true", help="here in the terminal, not in the browser")
    train.add_argument("--port", type=port, default=8321)
    train.add_argument("--no-browser", action="store_true", help="don't open the browser")
    chat = command("chat", cmd_chat, model=True)
    chat.add_argument("--customer", metavar="NUMBER", default="050-000-0001",
                      help="who is calling, see world/customers.json")
    chat.add_argument("--quiet", action="store_true", help="show only the conversation")
    chat.add_argument("--no-review", action="store_true", help="don't ask if the call went well")
    speech = command("voice", cmd_voice)
    speech.add_argument("--say", metavar="WORDS", help="what to say")
    speech.add_argument("--compare", action="store_true",
                        help="one Hebrew sentence from each speech service you have a key for")

    learn = command("learn", cmd_learn, model=True)
    learn.add_argument("--auto", action="store_true", help="take the trainer's answers from the answer key")
    drills = command("drill", cmd_drill, model=True)
    drills.add_argument("--split", choices=["visible", "hidden"], default="visible",
                        help="practice calls, or the ones repairs never see")
    drills.add_argument("--per-kind", metavar="N", type=calls, default=2, help="calls of each kind")
    drills.add_argument("--compare", action="store_true",
                        help="the handbook, the calls and the trainer's answers, step by step, with a chart")
    drills.add_argument("--regressions", action="store_true", help="only the calls that once went wrong")
    drills.add_argument("--answers", choices=["record", "replay"],
                        help="save the model's answers, or use the saved ones")
    drills.add_argument("--if-saved", action="store_true", help="with --answers replay: fine if there are none")
    drills.add_argument("--strict", action="store_true", help="end with an error if a call goes wrong")
    exam = command("exam", cmd_exam, model=True)
    exam.add_argument("skill")
    exam.add_argument("--calls", metavar="N", type=calls, default=35)
    levels = command("levels", cmd_levels)
    levels.add_argument("change", nargs="*", help=f"set <skill or all> <{' | '.join(gate.LEVELS)}>")
    other = command("swap", cmd_swap, model=True)
    other.add_argument("other", help="a provider, or provider:model, such as openai or anthropic:claude-sonnet-5-6")

    repair = command("fix", cmd_fix, model=True)
    repair.add_argument("--case", metavar="NAME", help="a failed test call from the last drill")
    repair.add_argument("--pr", action="store_true", help="push the branch and open a pull request")
    approve = command("approve", cmd_approve)
    approve.add_argument("id", nargs="?")
    reject = command("reject", cmd_reject)
    reject.add_argument("id", nargs="?")
    reject.add_argument("--why", default="", help="Rookie reads this before it tries again")

    command("reset", cmd_reset)
    record = command("record-demo", cmd_record_demo, model=True)
    record.add_argument("--out", metavar="FILE")
    return parser


def main(argv=None) -> None:
    for stream in (sys.stdout, sys.stderr):      # Windows may default to an alphabet without ₪ or Hebrew
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return welcome()
    if argv[0] in ("-h", "--help", "help"):
        return overview()
    if argv[0] not in ABOUT:
        close = difflib.get_close_matches(argv[0], ABOUT, 1)
        hint = f"Did you mean this?  {COMMAND} {close[0]}" if close else f"All of them:  {COMMAND} --help"
        raise SystemExit(f"\n{console.message(f'There is no command called {argv[0]}. {hint}')}\n")
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except models.NoModel as error:
        terminal.no_model(error)
        raise SystemExit(1) from error
    except Trouble as error:
        raise SystemExit(f"\n{console.message(str(error))}\n") from error
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("\n  Stopped.") from None
    except BrokenPipeError:                      # piped into head, or a pager that was closed
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except OSError as error:                     # a full disk, or a folder where Rookie may not write
        if not error.filename:
            raise
        raise SystemExit(f"\n{console.message(f'{error.filename}: {error.strerror}.')}\n") from error
    finally:
        if BUDGET.spent:
            cost = f"  This cost ${BUDGET.spent:.2f} in all. It stops by itself at ${BUDGET.limit:.2f}."
            print(dim(cost), file=sys.stderr)


if __name__ == "__main__":
    main()
