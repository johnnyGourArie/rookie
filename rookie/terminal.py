"""Rookie in the terminal: a typed call, and the trainer's part after it."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import ask, config, console, drill, fix, gate, models, pulls, scenarios, shadow, voice, words
from .config import COMMAND
from .console import bold, dim, green, out, red, yellow
from .lines import GREETING
from .loop import Call
from .memory import Memory
from .tools import Account, customers, total
from .trace import Trace

GOODBYE = ("bye", "goodbye", "ביי", "להתראות")
DONE = {"waive_late_fee": "late fee cancelled", "payment_plan": "bill split into payments",
        "payment_link": "payment link sent", "travel_bundle": "travel bundle added", "usage_alert": "usage alert is on",
        "stay_discount": "10% off for 12 months", "credit": "money given back"}


def no_model(why: Exception) -> None:
    console.title("Rookie has nothing to think with yet")
    out(console.message(str(why)))
    ways_to_think()


def ways_to_think() -> None:
    for number, way in enumerate(models.ways(), 1):
        console.title(f"{number}  {way['title']}")
        if way["about"]:
            console.paragraph(way["about"], 5, dim)
        for command in way["commands"]:
            out(f"     {bold(command)}")
        if way["after"]:
            console.paragraph(way["after"], 5, dim)
        if way["link"]:
            out("     " + dim(f"{way['link'][0]}: {way['link'][1]}"))
    out(f"\n  To see if it works:  {bold(COMMAND + ' check')}\n")


def caller_model(settings, answers=None):
    """Who plays the customer: a script for the stand-in, a small model otherwise."""
    if settings.provider == "standin":
        return None
    return models.load(settings, settings.customer_model, answers, effort="low")


# ------------------------------------------------------------ one call

def approver(action: str, args: dict, skill: str) -> bool:
    """The permission check stops here until the trainer has answered."""
    with console.still():
        return console.yes(words.bills(f"? May I {words.describe(action, args)}?"), False, console.COLUMN, yellow)


def phone_call(settings, model, record: dict, skills_dir: Path, quiet: bool = False,
               review_after: bool = True, root: Path = config.ROOT) -> None:
    """You are the customer, and afterwards the trainer."""
    policy = gate.Policy()
    ledger = gate.Ledger(policy, model.model)
    path = config.state_dir() / "traces" / f"{Trace().id}.jsonl"
    trace = Trace(path, lambda event: console.show(event, caller=False, detail=not quiet))
    call = Call(model, Account(record), gate.Gate(policy, ledger, approver), trace, skills_dir, settings)
    console.title("You are calling Hoopoe Telecom", f"You are {record['name']}, and your ID ends in "
                  f"{record['id_last4']}. Say “bye” to hang up.")
    if all(ledger.level(skill) == "watch" for skill in policy.skills()):
        console.paragraph("Rookie may only watch so far, so it cannot change anything on the account. As its trainer "
                          f"you can allow it, with your yes each time: {COMMAND} levels set all ask_first", color=dim)
    out()
    console.say("Rookie", GREETING["en"])
    while not call.over:
        out()
        try:
            text = console.listen("You") or "Hello?"
        except (EOFError, KeyboardInterrupt):
            break
        with console.busy("", console.COLUMN):
            call.hear(text)
        if text.lower().rstrip(".! ").endswith(GOODBYE):
            break
    with console.busy("", console.COLUMN):
        call.wrap_up()
    account = call.account
    trace.log("call_end", actions=account.actions, reason=account.reason,
              handed_over=account.handed_over, violations=account.violations, at=time.time())
    console.title("The call is over")
    console.fact("Account", "; ".join(DONE[action[0]] for action in account.actions) or "nothing changed")
    left = left_to_do(trace.events)
    if left:
        console.fact("Left for you", "; ".join(left))
    console.fact("Filed as", words.REASONS.get(account.reason, "nothing yet"))
    console.fact("Cost", "not priced" if not trace.cost_known else f"${trace.cost:.4f}" if trace.cost else "nothing")
    console.fact("Every step", str(path))
    broken_line = any(event["kind"] == "error" for event in trace.events)     # not a mistake of Rookie's
    if review_after and not broken_line:
        review(trace.events, account, model.model, root)


def left_to_do(events: list) -> list[str]:
    """What Rookie was not allowed to do. The caller heard that a colleague takes care of it: that is the trainer."""
    left, args = {}, {}
    for event in events:
        if event["kind"] == "tool":
            args = event["args"]
        elif event["kind"] == "gate" and event["level"] in ("watch", "suggest"):
            left[event["action"]] = words.bills(words.describe(event["action"], args))
        elif event["kind"] == "gate" and event["allowed"]:           # its trainer changed the level on the way
            left.pop(event["action"], None)
    return list(left.values())


def review(events: list, account, model_name: str, root: Path = config.ROOT) -> None:
    """The trainer's say after a call. A mistake is kept, ready to be repaired."""
    out()
    if console.yes("Did Rookie get that right?"):
        return
    chosen = [list(words.CHANGES)[pick] for pick in console.choose(
        "What should this call have changed on the account?", words.CHANGES.values(), "Numbers, or Enter for nothing:")]
    was = account.reason or "other"
    about = console.choose("What was the call about?", words.REASONS.values(),
                           f"A number, or Enter for {words.REASONS[was]}:")
    reason = list(words.REASONS)[about[0]] if about else was
    out()
    handover = console.yes("Should it have gone to a person?", False)
    note = console.ask("Anything Rookie should know? (or Enter)")
    case, lowered, blocked = fix.report_mistake(events, chosen, reason, handover, note, model_name, root)
    out()
    if blocked:
        console.paragraph(f"Rookie tried to do that ({', '.join(blocked)}) and was not allowed. That is its permission "
                          f"level, not its skill: {COMMAND} levels", color=yellow)
    if not case.problems:
        if not blocked:
            console.paragraph("Tests grade account changes, not wording, and on that measure the call was right. "
                              "If the words were wrong, edit the skill file.")
        return
    for problem in case.problems:
        console.entry(red("✗"), words.problem(problem), left=2)
    if case.changed_mind:
        console.entry(yellow("!"), f"Before, you said: “{words.SIDES['handbook']}” What you say now counts, for the "
                      "test calls as well.", left=2)
    show_levels_changed(lowered)
    if root == config.ROOT:
        out(f"\n  To let Rookie repair it:  {bold(COMMAND + ' fix')}")


def show_levels_changed(changes: list) -> None:
    """The program writes "late-fees -> suggest"."""
    for change in changes:
        skill, _, level = change.partition(" -> ")
        name, now = skill.replace("-", " "), level.replace("_", " ")
        console.entry(yellow("!"), f"Its permission for {name} is now “{now}”", left=2)


# ------------------------------------------------------------ many calls

def run_calls(calls: list, model, skills_dir, settings, callers, memory=None, keep: bool = True,
              **more) -> drill.Report:
    """Test calls, with a count that goes up while they run. If it breaks off, the next start goes on from there."""
    unfinished = Memory(settings, "unfinished.json") if keep and memory is None else None
    memory, right = memory or unfinished, []

    def done():
        return sum(memory.known(call, skills_dir) is not None for call in calls) if memory else 0
    before = f", {done()} of them done already" if unfinished and done() else ""
    try:
        with console.busy(f"{len(calls)} test calls with {model.model}{before}") as line:
            def heard(result):
                right.append(result.passed)
                line.text = f"{len(right)} of {len(calls)} test calls, {sum(right)} right"
            report = drill.run(calls, model, skills_dir, settings, callers, memory=memory, heard=heard, **more)
    except (models.ModelError, KeyboardInterrupt):
        if done():
            out(f"\n  {done()} of {len(calls)} test calls are done and kept. Start again, and it goes on from there.")
        raise
    if unfinished:
        report.broke_off = any(result.trace is None for result in report.results)
        Memory(settings).take_over(unfinished)             # a repair needs to know how they went
        unfinished.path.unlink(missing_ok=True)
    return report


def show_report(report) -> None:
    kinds: dict = {}
    for result in report.results:
        kinds.setdefault(result.scenario.kind, []).append(green("✓") if result.passed else red("✗"))
    out()
    for kind, marks in kinds.items():
        name = words.KINDS.get(kind, "A real call")
        for row in range(0, len(marks), 35):
            out(f"    {name if row == 0 else '':<28}{''.join(marks[row:row + 35])}")
    out()
    for result in report.failures():
        serious = "Serious. " if result.serious else ""
        console.entry(red("✗"), serious + ". ".join(words.problem(problem) for problem in result.problems),
                      result.scenario.id, left=4)
    if report.failures():
        out()
    kept = sum(result.trace is None for result in report.results)
    if kept:
        console.paragraph(f"{kept} of these " + (
            "ran before it broke off. The time and the cost are for the others." if report.broke_off else
            "were not run again, because no rule they read has changed."), 4, dim)
    cost = "not priced" if report.cost is None else f"${report.cost:.2f}" if report.cost else "free"
    out(f"  {bold(f'{report.passed} of {report.total} went right')}  "
        + dim(f"{report.model}, {console.clock(report.seconds)} minutes, {cost}"))


# ------------------------------------------------------------ study and questions

def study(model, skills_dir) -> tuple:
    text = f"Reading the handbook and {len(shadow.call_ids())} recorded calls with {model.model}"
    with console.busy(text) as line:
        def looking_again(why: str) -> None:
            line.text = why
        return shadow.study(model, skills_dir, looking_again)


def show_findings(findings: list) -> None:
    for verdict, heading, color in (("copy", "What it will copy", green), ("dont_copy", "What it will not copy", red),
                                    ("ask", "What it has to ask a person", yellow)):
        found = [finding for finding in findings if finding["verdict"] == verdict]
        if not found:
            continue
        console.title(heading)
        for finding in found:
            calls = finding["calls"]            # a recording keeps only how many there were
            seen = f"{calls} calls" if isinstance(calls, int) else (
                f"{len(calls)} calls: {', '.join(calls[:6])}{' and more' if len(calls) > 6 else ''}")
            console.entry(color("●"), finding["rule"], seen, left=2)


def show_score(result: dict) -> None:
    """The handbook and the calls are made up, so there is an answer key. A real company has none."""
    console.title(f"It found {result['found']} of the {result['total']} habits hidden in the calls, and copied "
                  f"{result['copied_bad_habits']} bad ones")
    for row in result["rows"]:
        wanted, got = words.VERDICTS[row["expected"]], words.VERDICTS[row["verdict"]]
        right = wanted == got
        console.entry(green("✓") if right else yellow("!"), words.HABITS[row["habit"]],
                      wanted if right else f"right would be: {wanted}. It said: {got}", left=2)


def ask_trainer(number: int, count: int, text: str, slowly: bool = False) -> None:
    console.gap()
    out(" " * console.COLUMN + dim(f"Question {number} of {count}"))
    console.say("Rookie", text, slowly)


def typed_answer(model):
    def answer(number, count, finding, text):
        ask_trainer(number, count, text)
        console.paragraph("1  do what they do    2  follow the handbook    or type a rule of your own",
                          console.COLUMN, dim)
        said = ""
        while not said:
            said = console.listen("Trainer")
        if said == "1":
            return "calls", "", words.SIDES["calls"]
        if said == "2":
            return "handbook", "", words.SIDES["handbook"]
        return (*ask.interpret(model, finding, said), said)
    return answer


def scripted_answer(number, count, finding, text):
    """The trainer in the answer key, for runs that nobody sits next to."""
    decision = scenarios.decisions().get(ask.habit_of(finding), "handbook")
    said = words.SIDES[decision]
    ask_trainer(number, count, text)
    console.say("Trainer", said)
    return decision, "", said


# ------------------------------------------------------------ repair

class Progress:
    """Shows a repair while it happens. Used as `progress` by fix.repair and pulls.approve."""

    def __init__(self):
        self.line = None

    def _wait(self, text: str) -> None:
        if self.line is None:
            self.line = console.busy(text)
            self.line.__enter__()
        self.line.text = text

    def done(self) -> None:
        if self.line:
            self.line.__exit__()
            self.line = None

    def __call__(self, kind: str, **data) -> None:
        if kind == "testing":
            self._wait(f"Test calls {'with the change' if data['side'] == 'after' else 'as it was'}: "
                       f"{data['done']} of {data['total']}")
            return
        if kind == "github":
            self._wait(f"Waiting for the tests on GitHub: {data['done']} of {data['total']} done")
            return
        self.done()
        if kind == "thinking":
            console.title(f"Attempt {data['attempt']}")
            self._wait("Reading the call that went wrong")
        elif kind == "proposal":
            console.paragraph(words.plainly(data["why"]))
            out()
            out("  " + dim(f"skills/{data['skill']}.md"))
            for line in data["removed"]:
                show_rule("-", line)
            for line in data["added"]:
                show_rule("+", line)
            out()
        elif kind == "rejected":
            console.entry(red("✗"), f"Not good enough: {words.plainly(data['why'])}", left=2)


def show_rule(mark: str, line: str) -> None:
    """A line that a repair takes out or puts in: "- Never cancel a late fee. [H-3.2]"."""
    text, source = re.fullmatch(r"[-+] ?(.*?)(?: \[([^\]]*)\])?", line).groups()
    color = green if mark == "+" else red
    console.entry(color(mark), text, words.source(source or ""), left=2, color=color)


def show_repair(result) -> None:
    """What the tests said. The change itself is on the screen already."""
    console.table("Test calls that went right", [["", "before", "after"], *pulls.scores(result.check)])
    out()
    console.paragraph(pulls.ran_again(result.check), color=dim)
    console.paragraph("Rookie wrote every added line itself, so check that each one is what you want.")


def repair_here(settings, model, root: Path) -> None:
    """On a private copy: repair the mistake that was just reported, with no git and no pull request."""
    case = fix.saved_mistake(root)
    if case is None:
        return
    (config.state_dir() / "mistake.json").unlink()
    out()
    if not console.yes("Let Rookie repair it now?"):
        return
    while True:
        progress = Progress()
        try:
            result = fix.repair(case, settings, model, caller_model(settings), root=root, progress=progress)
        finally:
            progress.done()
        if not result.ok:
            console.gap()
            console.paragraph(f"No safe repair after {result.attempts} attempts. Nothing was changed.")
            return
        show_repair(result)
        if console.yes("Approve this change?", False):
            break
        why = console.ask("Why not? Rookie will try again. (Enter leaves everything as it was)")
        if not why:
            return
        case.tried.append(fix.not_this(case.failed_at, result.change(), "trainer", why))
    fix.apply_here(result, root)
    skill = result.proposal["skill"]
    ledger = gate.Ledger(gate.Policy(), model.model)
    if (skill in ledger.data and ledger.level(skill) in ("watch", "suggest")
            and console.yes(f"May it act on {skill.replace('-', ' ')} again, with your yes each time?")):
        ledger.set(skill, "ask_first")
    console.entry(green("✓"), "Approved. Make the same call again and see.", left=2)


# ------------------------------------------------------------ voices

def compare_voices(folder: Path) -> None:
    """The same Hebrew sentence with every voice there is a key for, and what every set of ears heard."""
    if not voice.voices(voice.SAMPLE):
        raise voice.VoiceError("Nothing here speaks Hebrew. "
                               "Put ELEVENLABS_API_KEY or GEMINI_API_KEY in a file called .env.")
    folder.mkdir(parents=True, exist_ok=True)
    console.title("One sentence in Hebrew", voice.SAMPLE)
    for service in voice.voices(voice.SAMPLE):
        console.title(voice.NAMES[service])
        try:
            audio, mime = voice.speak(voice.SAMPLE, service)
        except voice.VoiceError as error:
            console.entry(red("✗"), str(error), left=2)
            continue
        path = folder / f"{service}.{voice.EXTENSIONS[mime]}"
        path.write_bytes(audio)
        console.fact("Listen to", str(path))
        for ears in voice.ears():
            try:
                heard = voice.transcribe(audio, mime, "he", ears)
            except voice.VoiceError as error:
                heard = str(error)
            console.fact(f"{voice.NAMES[ears]} heard", heard)


# ------------------------------------------------------------ your turn

def train(settings, model, root: Path, taught: bool = False) -> None:
    """You are the trainer, from its first morning on. Or you go on with a Rookie that you `taught` before."""
    skills_dir = root / "skills"
    console.title(f"You are the trainer. Rookie {'still knows what you taught it' if taught else 'starts today'}.",
                  "Everything you do here stays in a copy of your own.")
    out()
    findings = shadow.load() if taught else study(model, skills_dir)[0]
    show_findings(findings)
    before = ask.load()
    questions = len(ask.pick(findings)) - len(before)
    if questions > 0 or not taught:
        console.title(f"Before its first call it has {questions} question{'s' * (questions != 1)} for you")
        answers = ask.interview(findings, typed_answer(model), len(before))
        ask.save(before + answers)
        ask.apply(answers, skills_dir)
        out()
        if console.yes("May Rookie change accounts, if you say yes each time?"):
            ledger = gate.Ledger(gate.Policy(), model.model)
            for skill in ledger.data:
                ledger.set(skill, "ask_first")

    everyone = customers()
    while True:
        lines = []
        for customer in everyone:
            last = [f"₪{total(bill)}" for bill in customer["bills"][-2:]]        # a new customer has fewer than two
            lines.append(f"{customer['name']:<16}{dim('last bill ' + ', now '.join(last) if last else 'no bill yet')}")
        chosen = console.choose("Now call it, and try to break it. Who is calling?", lines,
                                "A number, or Enter to stop:")
        if not chosen:
            return
        phone_call(settings, model, everyone[chosen[0]], skills_dir, root=root)
        repair_here(settings, model, root)
