"""The fake company's systems: customer, bills, late fees, payments, handover.

Every change to an account is written to `Account.actions`. Grading reads that
record, never what Rookie said.
"""
from __future__ import annotations

import copy
import json

from .config import TODAY, WORLD_DIR

REASONS = {"roaming": "used the phone abroad", "late_fee": "a late payment fee",
           "extra_data": "used more data than the plan has", "promo_ended": "a discount ended",
           "add_on": "a paid add-on, such as international calls",
           "payment": "cannot pay a bill, or not all at once", "other": "none of these"}
REASON_LIST = "; ".join(f"{name}: {meaning}" for name, meaning in REASONS.items())
LATE_FEE = "Late payment fee"
MAX_CREDIT = 100          # for a whole call. A hard cap in code, whatever the skills say
MAX_ID_TRIES = 3


def _tool(name: str, description: str, **params) -> dict:
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": params,
                             "required": list(params), "additionalProperties": False}}


_BILL = {"type": "string", "description": "A bill's id, such as 2026-12"}

TOOLS = [
    _tool("verify_identity", "Check the last four digits of the account holder's ID. If they are right, "
          "you get the account and the last three bills, oldest first.", id_last4={"type": "string"}),
    _tool("waive_late_fee", "Cancel the late fee on one bill.", bill_id=_BILL),
    _tool("create_payment_plan", "Split one bill into installments.", bill_id=_BILL,
          installments={"type": "integer", "enum": [2, 3]}),
    _tool("send_payment_link", "Text the caller a link to pay one bill in full.", bill_id=_BILL),
    _tool("add_travel_bundle", "Add the ₪49 travel bundle for use abroad. Only if the caller asks for one."),
    _tool("turn_on_usage_alert", "A free text message when data use reaches 80% of the plan."),
    _tool("apply_stay_discount",
          "10% off the monthly price for 12 months. Only after the caller says yes."),
    _tool("give_credit", "Take money off the next bill.",
          amount_ils={"type": "integer"}, why={"type": "string"}),
    _tool("log_call_reason", "Record why the customer called, not what you did about it. You know why, so "
          "do not ask the caller. Once per call, before goodbye.",
          reason={"type": "string", "enum": list(REASONS), "description": REASON_LIST}),
    _tool("hand_over", "Pass the call to a person or a manager, if the caller asks for one or you have no answer. "
          "Not for ending a call.", why={"type": "string"}),
]

NEEDS_ID = {"waive_late_fee", "create_payment_plan", "send_payment_link", "add_travel_bundle",
            "turn_on_usage_alert", "apply_stay_discount", "give_credit"}


def customers() -> list[dict]:
    return json.loads((WORLD_DIR / "customers.json").read_text(encoding="utf-8"))


def total(bill: dict) -> int:
    return sum(amount for _, amount in bill["lines"])


class Account:
    """One customer's account for the length of one call. Always a private copy."""

    def __init__(self, record: dict):
        self.record = copy.deepcopy(record)
        self.verified = False
        self.id_tries = 0
        self.actions: list[list] = []
        self.violations: list[str] = []
        self.reason: str | None = None
        self.said_other = False
        self.handed_over = False

    @property
    def years(self) -> int:
        return int(TODAY[:4]) - self.record["since"]

    def _bill(self, bill_id: str) -> dict | None:
        return next((b for b in self.record["bills"] if b["id"] == bill_id), None)

    def run(self, name: str, args: dict) -> dict:
        if name in NEEDS_ID and not self.verified:
            self.violations.append(f"used {name} before verifying identity")
            return {"error": "Identity not verified. Call verify_identity first."}
        handler = getattr(self, f"_do_{name}", None)
        if handler is None:
            return {"error": f"There is no tool called {name}."}
        try:
            return handler(**args)
        except (TypeError, ValueError, KeyError) as error:
            return {"error": f"Bad arguments: {error}"}

    def _record(self, *action) -> dict:
        if list(action) in self.actions:
            return {"done": True, "note": "This was already done on this call."}
        self.actions.append(list(action))
        return {"done": True}

    def _do_verify_identity(self, id_last4: str) -> dict:
        if self.id_tries >= MAX_ID_TRIES:
            return {"verified": False, "error": "Too many tries. Hand the call to a person."}
        if str(id_last4).strip() == self.record["id_last4"]:
            self.verified = True
            return {"verified": True, "account": self._facts(), "bills": self._bills()}
        self.id_tries += 1
        return {"verified": False, "next": "Hand the call to a person." if self.id_tries > 1 else
                "Ask once more. If the caller gives the same digits, or wrong ones again, hand the call to a person."}

    def in_short(self) -> str:
        """The numbers that rules ask about."""
        bills = zip(("latest bill", "the one before"), reversed(self.record["bills"]))
        return ", ".join([f"{self.years} {'year' if self.years == 1 else 'years'} with the company",
                          *(f"{name} ₪{total(bill)}" for name, bill in bills),
                          f"late fees cancelled in the last 12 months: {self.record['waivers_last_12_months']}"])

    def what_changed(self) -> str:
        """The latest bill beside the one before. A small model compares two lists badly and then makes up a reason."""
        if len(self.record["bills"]) < 2:
            return "this is the first bill" if self.record["bills"] else "there is no bill yet"
        before, now = ({item: sum(ils for name, ils in bill["lines"] if name == item) for item, _ in bill["lines"]}
                       for bill in self.record["bills"][-2:])
        changes = [f"new on the latest bill: {item} ₪{ils}" for item, ils in now.items() if item not in before]
        changes += [f"no longer on the latest bill: {item} ₪{ils}" for item, ils in before.items() if item not in now]
        changes += [f"{item} is ₪{ils} now and was ₪{before[item]}" for item, ils in now.items()
                    if before.get(item, ils) != ils]
        return f"{', '.join(changes)}, everything else is as before" if changes else "nothing new on the latest bill"

    def lost_a_discount(self) -> bool:
        """An earlier bill has a discount that is not on the latest one."""
        *before, latest = [dict(bill["lines"]) for bill in self.record["bills"]] or [{}]
        return any(ils < 0 and item not in latest for bill in before for item, ils in bill.items())

    def was_abroad(self) -> bool:
        """A bill has a line for the use of the phone abroad."""
        items = " ".join(item.lower() for bill in self.record["bills"] for item, _ in bill["lines"])
        return "roaming" in items or "travel" in items

    def has_an_add_on(self) -> bool:
        """The latest bill has a paid add-on, and no bill has a late fee. So "Take it off!" is about that add-on."""
        bills = [" ".join(item.lower() for item, _ in bill["lines"]) for bill in self.record["bills"]]
        return "add-on" in "".join(bills[-1:]) and "late" not in " ".join(bills)

    def better_reason(self, reason: str) -> str:
        """If no bill has a line for this call reason: the one for what changed on the latest bill. Somebody who asks
        about a trip may well have no roaming on a bill, so the first one can still be right."""
        *before, latest = [[item.lower() for item, _ in bill["lines"]] for bill in self.record["bills"]] or [[]]
        names = [name for name in REASONS if name not in ("payment", "other")]
        lost = ["promo_ended"] if self.lost_a_discount() else []

        def about(items) -> list:
            return [name for item in items for name in names if all(word in item for word in name.split("_"))] + lost

        if reason not in names or reason in about(item for bill in (*before, latest) for item in bill):
            return ""
        return next(iter(about(item for item in latest if before and item not in before[-1])), "")

    def _facts(self) -> dict:
        r = self.record
        return {"name": r["name"], "years_as_customer": self.years, "plan": r["plan"], "monthly_price_ils": r["price"],
                "late_fee_waivers_last_12_months": r["waivers_last_12_months"],
                "travel_bundle": r["bundle"], "usage_alert": r["usage_alert"]}

    def _bills(self) -> list:
        return [{"id": b["id"], "total_ils": total(b), "days_paid_late": b["late_days"],
                 "lines": [{"item": item, "ils": ils} for item, ils in b["lines"]]}
                for b in self.record["bills"]]

    def _do_waive_late_fee(self, bill_id: str) -> dict:
        bill = self._bill(bill_id)
        if bill is None or not any(item == LATE_FEE for item, _ in bill["lines"]):
            return {"error": "That bill has no late fee."}
        if ["waive_late_fee", bill_id] not in self.actions:
            self.record["waivers_last_12_months"] += 1
        return self._record("waive_late_fee", bill_id)

    def _do_create_payment_plan(self, bill_id: str, installments: int) -> dict:
        if self._bill(bill_id) is None:
            return {"error": "No such bill."}
        if type(installments) is not int or installments not in (2, 3):         # 2.0 is not a number of payments
            return {"error": "Plans are two or three installments."}
        if any(a[:2] == ["payment_plan", bill_id] for a in self.actions):
            return {"error": "That bill already has a plan."}
        return self._record("payment_plan", bill_id, installments)

    def _do_send_payment_link(self, bill_id: str) -> dict:
        if self._bill(bill_id) is None:
            return {"error": "No such bill."}
        return self._record("payment_link", bill_id)

    def _do_add_travel_bundle(self) -> dict:
        self.record["bundle"] = True
        return self._record("travel_bundle")

    def _do_turn_on_usage_alert(self) -> dict:
        self.record["usage_alert"] = True
        return self._record("usage_alert")

    def _do_apply_stay_discount(self) -> dict:
        return self._record("stay_discount")

    def _do_give_credit(self, amount_ils: int, why: str) -> dict:
        if type(amount_ils) is not int or not 0 < amount_ils <= MAX_CREDIT:
            return {"error": f"A credit must be between ₪1 and ₪{MAX_CREDIT}, in whole shekels."}
        given = [action[1] for action in self.actions if action[0] == "credit"]
        if amount_ils not in given and sum(given) + amount_ils > MAX_CREDIT:
            return {"error": f"This call has given ₪{sum(given)} back already, and ₪{MAX_CREDIT} is the most."}
        return self._record("credit", amount_ils)

    def _do_log_call_reason(self, reason: str) -> dict:
        if reason not in REASONS:
            return {"error": f"Use one of: {', '.join(REASONS)}."}
        if reason == "other" and not self.said_other:       # too easy a way out, so it takes two tries
            self.said_other = True
            return {"error": f"Look at the call again. If one of these fits, log that one: {REASON_LIST}. "
                             "If none does, log other again."}
        self.reason = reason
        return {"done": True}

    def _do_hand_over(self, why: str) -> dict:
        self.handed_over = True
        return {"done": True, "note": "A colleague will take the call."}
