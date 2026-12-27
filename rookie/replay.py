"""Plays a saved session with no API key, and records new ones.

A recording is a list of events, the same ones the trace of a call holds, with a
few extra lines for the parts that are not calls.
"""
from __future__ import annotations

import datetime
import json
import os
import tempfile
import time
from pathlib import Path

from . import ask, console, gate, shadow, skills, terminal, trace, words
from .config import DAY_ONE_DIR, ROOT, Trouble
from .console import bold, dim, out, yellow
from .lines import GREETING
from .loop import Call
from .scenarios import decisions
from .tools import Account
from .trace import Trace

DEMO = ROOT / "recordings" / "demo.jsonl"
STORY = ["There's an extra charge on my bill. What is it?", "It's 3815.",
         "Can you cancel it? I've been with you for years.", "OK, thank you. Bye."]


def play(path: Path = DEMO, fast: bool = False) -> None:
    """A recorded session, or the log of one call."""
    path = Path(path)
    if not path.is_file():
        raise Trouble(f"There is no recording at {path}.")
    try:
        events = trace.read(path)
        kinds = [event["kind"] for event in events]
    except (ValueError, LookupError, TypeError):
        kinds = []
    if not kinds:
        raise Trouble(f"{path} is neither a recording nor the log of a call.")
    session, slowly = kinds[0] == "start", console.WATCHED and not fast
    asked = [event for event in events if event["kind"] == "question"]
    chapter = 0
    for event in events:
        kind = event["kind"]
        if session and kind == "model":             # how long each answer took says more about the computer
            continue
        if kind == "start":
            date = datetime.date.fromisoformat(event["date"])
            console.title(f"Rookie's first day, recorded on {date.day} {date:%B %Y}", (
                "This one is with the stand-in, a script: it shows how Rookie works, not how well a model does."
                if event["stand_in"] else f"A real session with {event['model']}, an open model on a small computer. "
                "The waiting for its answers is left out."))
        elif kind == "chapter":
            chapter += 1
            out(f"\n\n  {console.badge(chapter)} {bold(event['text'])}\n")
        elif kind == "note":
            console.gap()
            console.paragraph(event["text"], color=dim)
        elif kind == "finding":                     # together, sorted by what became of them
            if event is next(e for e in events if e["kind"] == "finding"):
                terminal.show_findings([e for e in events if e["kind"] == "finding"])
        elif kind == "question":
            terminal.ask_trainer(asked.index(event) + 1, len(asked), event["text"], slowly)
        elif kind == "answer":
            console.say("Trainer", event["text"], slowly)
        elif kind == "approval" or (kind == "gate" and event["level"] == "ask_first" and not session):
            wish = event.get("text") or console.doing()
            console.entry(yellow("?"), words.bills(f"May I {wish}?") if "text" in event else wish,
                          "Its trainer says yes" if event.get("allowed", True) else "Its trainer says no", color=yellow)
        else:
            console.show(event, slowly=slowly)
        if slowly:
            time.sleep(0.7 if kind in ("caller", "rookie", "question", "answer", "approval", "chapter") else 0.3)
    if session:
        console.title("That was the short version")
        console.command("tour", "the whole day in your browser, with sound", 10)
        console.command("check", "what you need to call it yourself", 10)
        out()


def record(model, settings, customer: dict, path: Path = DEMO) -> int:
    """Run the demo story with the current model and save it. Touches no real state."""
    events: list = []

    def add(kind, **data):
        events.append({"kind": kind, **data})

    def one_call(skills_dir):
        def keep(event):
            if event["kind"] != "call_start":
                events.append(event)

        def approve(action, args, skill):
            add("approval", text=words.describe(action, args))
            return True

        policy = gate.Policy()
        ledger = gate.Ledger(policy, model.model)
        for skill in policy.skills():
            ledger.set(skill, "ask_first")
        call = Call(model, Account(customer), gate.Gate(policy, ledger, approve),
                    Trace(listener=keep), skills_dir, settings)
        add("rookie", text=GREETING["en"])
        for line in STORY:
            call.hear(line)
        call.wrap_up()

    before = os.environ.get("ROOKIE_STATE")
    with tempfile.TemporaryDirectory() as folder:
        os.environ["ROOKIE_STATE"] = folder
        try:
            skills_dir = Path(folder) / "skills"
            skills.copy_folder(DAY_ONE_DIR, skills_dir)
            add("start", model=model.model, stand_in=settings.provider == "standin",
                date=datetime.date.today().isoformat())
            add("chapter", text="Day one. Rookie knows only the handbook.")
            one_call(skills_dir)
            add("chapter", text=f"It reads {len(shadow.call_ids())} recorded calls.")
            findings, _, result = shadow.study(model, skills_dir, lambda text: add("note", text=f"{text}."))
            for f in findings:
                add("finding", verdict=f["verdict"], rule=f["rule"], calls=len(f["calls"]))
            add("note", text=f"Found {result['found']} of the {result['total']} habits planted in "
                             f"the calls, and copied {result['copied_bad_habits']} bad ones.")
            add("chapter", text="Rookie calls its trainer.")
            answers = []
            for finding in ask.pick(findings):
                decision = decisions().get(ask.habit_of(finding), "handbook")
                said = words.SIDES[decision]
                add("question", text=ask.question(finding))
                add("answer", text=said)
                answers.append(ask.record(finding, decision, "", said))
            ask.apply(answers, skills_dir)
            add("chapter", text="The same call, after learning.")
            one_call(skills_dir)
        finally:
            if before is None:
                del os.environ["ROOKIE_STATE"]
            else:
                os.environ["ROOKIE_STATE"] = before
    failed = [e for e in events if e["kind"] == "error"]
    if failed:
        raise Trouble(f"Not saved, because the model failed during the story. {failed[0]['error']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), "utf-8")
    return len(events)
