"""Shows a call's events in the terminal. Used live and by replay."""
from __future__ import annotations

import json
import os
import sys

_ON = sys.stdout.isatty() and "NO_COLOR" not in os.environ
if _ON and os.name == "nt":
    os.system("")                                # switches on colours in an older Windows console


def paint(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _ON else text


def dim(text): return paint("2", text)
def bold(text): return paint("1", text)
def green(text): return paint("32", text)
def red(text): return paint("31", text)
def yellow(text): return paint("33", text)


def describe(action: str, args: dict) -> str:
    """An action in plain words, for approval prompts."""
    bill = args.get("bill_id", "")
    return {
        "waive_late_fee": f"cancel the late fee on bill {bill}",
        "create_payment_plan": f"split bill {bill} into {args.get('installments')} payments",
        "send_payment_link": f"text a payment link for bill {bill}",
        "add_travel_bundle": "add the ₪49 travel bundle",
        "turn_on_usage_alert": "turn on the usage alert",
        "apply_stay_discount": "apply 10% off for 12 months",
        "give_credit": f"give back ₪{args.get('amount_ils')} ({args.get('why', '')})",
    }.get(action, f"{action} {args}")


def show(event: dict, caller: bool = True, detail: bool = True) -> None:
    kind = event["kind"]
    if kind == "caller" and caller:
        print(f"\n{bold('Caller:')} {event['text']}")
    elif kind == "rookie":
        print(f"{bold(green('Rookie:'))} {event['text']}")
    elif kind == "handover":
        print(red(f"  Handed to a person: {event['why']}"))
    elif kind == "error":
        print(red(f"  Error: {event['error']}"))
    elif not detail:
        return
    elif kind == "reminded":
        print(yellow("  reminded: read the skill for this before you answer"))
    elif kind == "held_back":
        print(yellow(f"  held back: it was about to {event['why']}"))
    elif kind == "cut":
        print(yellow(f"  left out: {event['left_out'].strip()}"))
    elif kind == "hung_up":
        print(yellow("  the caller hung up, and the call reason is still missing"))
    elif kind == "skill":
        print(dim(f"  opens skill {event['name']}"))
        for rule in event["rules"]:
            print(dim(f"    - {rule['text']}  [{rule['source']}]"))
    elif kind == "tool" and event["name"] != "open_skill":
        print(dim(f"  -> {event['name']} {json.dumps(event['args'], ensure_ascii=False)}"))
    elif kind == "gate" and event["level"] != "exam":
        verdict = "allowed" if event["allowed"] else "blocked"
        print(yellow(f"  gate: {event['skill']} is at '{event['level']}': {verdict}"))
    elif kind == "result":
        text = json.dumps(event["result"], ensure_ascii=False)
        print(dim(f"  <- {text if len(text) <= 160 else text[:157] + '...'}"))
    elif kind == "model" and (event["input_tokens"] or event["output_tokens"]):
        cost = "" if event.get("cost_usd") is None else f", ${event['cost_usd']:.4f}"
        tokens = event["input_tokens"] + event.get("cache_read_tokens", 0)
        print(dim(f"  (model {event['seconds']}s, {tokens} in, {event['output_tokens']} out{cost})"))
