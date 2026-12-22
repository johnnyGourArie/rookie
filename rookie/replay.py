"""Plays a saved session with no API key, and records new ones.

A recording is a list of events, the same ones the trace of a call holds, with a
few extra lines for the parts that are not calls.
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from . import ask, console, gate, shadow, skills
from .config import DAY_ONE_DIR, ROOT
from .loop import GREETING, Call
from .scenarios import decisions
from .tools import Account
from .trace import Trace

DEMO = ROOT / "recordings" / "demo.jsonl"
STORY = ["There's an extra charge on my bill. What is it?", "It's 3815.",
         "Can you cancel it? I've been with you for years.", "OK, thank you. Bye."]
HEADINGS = {"copy": "copy", "dont_copy": "don't copy", "ask": "ask a person"}


def play(path: Path = DEMO, fast: bool = False) -> None:
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"No recording at {path}.")
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    wait = not fast and sys.stdout.isatty()
    session = events[0]["kind"] == "start"          # not a plain call log
    for event in events:
        kind = event["kind"]
        if session and kind == "model":             # how long each answer took says more about the computer
            continue
        if kind == "start":
            print(console.bold(f"A saved session, recorded {event['date']}. No key needed."))
            if event["stand_in"]:
                print(console.yellow("Recorded with the scripted stand-in, not a real model: it shows "
                                     "how Rookie works, not how well a model does."))
            else:
                print(console.dim(f"Model: {event['model']}. The waiting for its answers is left out."))
        elif kind == "chapter":
            print(console.bold(f"\n== {event['text']}"))
        elif kind == "note":
            print(event["text"])
        elif kind == "finding":
            print(f"  {HEADINGS[event['verdict']]:13} {event['rule']}"
                  + console.dim(f"  ({event['calls']} calls)"))
        elif kind == "question":
            print(f"\n{console.bold(console.green('Rookie:'))} {event['text']}")
        elif kind == "answer":
            print(f"{console.bold('Trainer:')} {event['text']}")
        elif kind == "approval":
            print(console.yellow(f"  Rookie asks: may I {event['text']}?  Trainer: yes"))
        else:
            console.show(event)
        if wait:
            time.sleep(0.9 if kind in ("caller", "rookie", "question", "answer", "approval") else 0.15)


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
            add("approval", text=console.describe(action, args))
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
                words = ("Do what the representatives do." if decision == "calls"
                         else "Follow the handbook.")
                add("question", text=ask.question(finding))
                add("answer", text=words)
                answers.append(ask.record(finding, decision, "", words))
            ask.apply(answers, skills_dir)
            add("chapter", text="The same call, after learning.")
            one_call(skills_dir)
            add("note", text="\nYour turn: python3 -m rookie train")
        finally:
            if before is None:
                del os.environ["ROOKIE_STATE"]
            else:
                os.environ["ROOKIE_STATE"] = before
    failed = [e for e in events if e["kind"] == "error"]
    if failed:
        raise SystemExit(f"Not saved, the model failed during the story: {failed[0]['error']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), "utf-8")
    return len(events)
