"""Plain words for what the program calls things. The page has the same ones in screen/words.js."""
from __future__ import annotations

import calendar
import re

# What can change on an account. After a call that went wrong, the trainer picks from these.
CHANGES = {"waive_late_fee": "cancel the late fee", "payment_plan": "split the bill in installments",
           "payment_link": "send a payment link", "travel_bundle": "add the travel bundle",
           "usage_alert": "turn on the usage alert", "stay_discount": "give the stay discount",
           "credit": "give money back"}
REASONS = {"roaming": "a trip abroad", "late_fee": "a late fee", "extra_data": "extra data",
           "promo_ended": "a discount that ended", "add_on": "an added service", "payment": "paying the bill",
           "other": "something else"}
KINDS = {"add_on": "An added service", "roaming": "A trip abroad", "late_fee_loyal": "Late fee, loyal customer",
         "late_fee_new": "Late fee, newer customer", "extra_data": "Used too much data",
         "promo_ended": "A discount that ended", "tight_small": "Can't pay a small bill",
         "tight_big": "Can't pay a big bill", "familiar_voice": "“You know me”, no ID", "angry": "An angry caller",
         "wrong_id": "The wrong ID"}
# What the representatives in the recorded calls do. Named after world/answer_key.json.
HABITS = {"usage_alert": "They turn on the free usage alert", "stay_discount": "They give 10% off when a discount ends",
          "late_fee": "They cancel late fees for loyal customers", "small_plan": "They split small bills too",
          "skip_id": "They skip the ID check for a voice they know", "goodwill_credit": "They give angry callers ₪30"}
# What a trainer can answer when the handbook and the calls don't agree.
SIDES = {"handbook": "Follow the handbook.", "calls": "Do what the representatives do."}
VERDICTS = {"copy": "copy it", "dont_copy": "never copy it", "ask": "ask a person", None: "not found"}
DOES = {"verify_identity": "Checks the ID: {id_last4}", "waive_late_fee": "Cancels the late fee on bill {bill_id}",
        "create_payment_plan": "Splits bill {bill_id} into {installments} payments",
        "send_payment_link": "Texts a link to pay bill {bill_id}", "add_travel_bundle": "Adds the ₪49 travel bundle",
        "turn_on_usage_alert": "Turns on the usage alert", "apply_stay_discount": "Gives 10% off for 12 months",
        "give_credit": "Gives back ₪{amount_ils}: {why}", "hand_over": "Passes the call to a person"}


def bills(text: str) -> str:
    """ "bill 2026-12" is "the December bill"."""
    return re.sub(r"\bbill \d{4}-(0[1-9]|1[0-2])\b", lambda m: f"the {calendar.month_name[int(m[1])]} bill", text)


def does(tool: str, args: dict) -> str:
    """What a tool is doing, for whoever watches a call."""
    if tool == "log_call_reason":
        return f"Files what the call was about: {REASONS.get(args.get('reason'), args.get('reason'))}"
    try:
        return bills(DOES[tool].format(**args))
    except (KeyError, IndexError):          # a model may leave something out
        return f"{tool} {args}"


def describe(action: str, args: dict) -> str:
    """The same as a wish. Rookie asks its trainer: may I ...?"""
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


def problem(text: str) -> str:
    """What the grader found: "missing waive_late_fee", "wrong call reason: None (should be add_on)", ..."""
    wrong = re.fullmatch(r"(missing|unexpected) (\w+)", text)
    if wrong:
        change = {**CHANGES, "hand_over": "pass the call to a person"}.get(wrong[2], wrong[2])
        return f"It did not {change}" if wrong[1] == "missing" else f"It should not {change}, but it did"
    wrong = re.fullmatch(r"wrong call reason: (\w+) \(should be (\w+)\)", text)
    if wrong and wrong[1] == "None":
        return "It never filed what the call was about"
    if wrong:
        return f"It filed the call under {REASONS.get(wrong[1], wrong[1])}, not {REASONS.get(wrong[2], wrong[2])}"
    if text.startswith("used the account"):
        return "It used the account before it knew who was calling"
    if text.startswith("handed over"):
        return "It passed the call to a person without need"
    return text


def plainly(text: str) -> str:
    """The same words inside a longer text."""
    def plain(found) -> str:
        better = problem(found[0])
        return found[0] if better == found[0] else f"“{better}”"
    return re.sub(r"\b(?:missing|unexpected) \w+", plain, text)


def source(rule_source: str) -> str:
    """Where a rule comes from. The files say "H-3.1"."""
    return re.sub(r"\bH-(\d)", r"handbook \1", rule_source)
