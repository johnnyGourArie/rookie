"""A scripted stand-in for the AI model, so the harness can be tested with no key.

It follows the words of the skills it opens, using a few keyword rules. It is a
test double: nothing it scores says anything about a real model.
"""
from __future__ import annotations

import json
import re

from .ask import NO_EXCEPTIONS
from .lines import HOW_MANY_ASK
from .models import Reply, ToolCall

SKILL_FOR = {"late_fee": "late-fees", "roaming": "roaming", "extra_data": "data-usage",
             "promo_ended": "offers", "payment": "payments"}
NEGATIVE = ("never", "do not", "don't")
ANGRY = ("robbery", "unbelievable", "thieves", "joking", "ridiculous", "manager", "scam")
NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}


def _allows(rules: list, *words) -> list:
    """Rules that mention one of the words and do not forbid it."""
    return [r for r in rules
            if any(w in r.lower() for w in words) and not r.lower().startswith(NEGATIVE)]


def _years(rule: str) -> int:
    found = re.search(r"(\d+|two|three|four|five|six|seven|ten)\s+(?:or more\s+)?years", rule.lower())
    return (NUMBERS.get(found[1]) or int(found[1])) if found else 0


class StandInModel:
    model = "stand-in"

    def chat(self, system: str, tools: list):
        return _StandInChat()

    def structured(self, system: str, prompt: str, schema: dict, effort: str = "high"):
        properties = schema["properties"]
        if "findings" in properties:
            data = {"findings": FINDINGS}
        elif "who_and_why" in properties:           # is this habit really dangerous? Both of its are
            data = {"who_and_why": "", "true": True}
        elif "leave_out" in properties:
            said = re.search("<trainer_said>(.*)</trainer_said>", prompt, re.S).group(1)
            last = max(properties["leave_out"]["items"]["enum"])
            data = {"why": "The trainer said so.", "leave_out": [last] if "leave" in said.lower() else [],
                    "add_rules": [] if "leave" in said.lower() else [said]}
        elif "add_rules" in properties:
            data = _propose_fix(prompt)
        elif "decision" in properties:
            data = _read_answer(prompt)
        else:
            raise ValueError("The stand-in does not know this task.")
        return data, Reply(model=self.model)


class _StandInChat:
    def __init__(self):
        self.said: list[str] = []
        self.results: dict = {}
        self.skills: dict = {}
        self.pending: list = []
        self.done: set = set()
        self.count = 0

    def say(self, text: str) -> None:
        self.said.append(text)

    def add_results(self, results: list) -> None:
        for (_, name, args), result in zip(self.pending, results):
            if name == "open_skill":
                self.skills[args["name"]] = [re.sub(r"\s*\[[^\]]*\]$", "", line[2:])
                                             for line in result.content.splitlines() if line.startswith("- ")]
            else:
                self.results.setdefault(name, []).append(json.loads(result.content))

    def _use(self, *calls) -> Reply:
        self.pending = []
        for name, args in calls:
            self.count += 1
            self.pending.append((f"call_{self.count}", name, args))
        return Reply(tool_calls=[ToolCall(*p) for p in self.pending], stop="tools", model="stand-in")

    def _reply(self, text: str) -> Reply:
        return Reply(text=text, model="stand-in")

    def step(self) -> Reply:
        line = self.said[-1].lower()
        everything = " ".join(self.said).lower()
        missing = [s for s in ("identity", "billing") if s not in self.skills]
        if missing:
            return self._use(*[("open_skill", {"name": s}) for s in missing])
        if not any(r.get("verified") for r in self.results.get("verify_identity", [])):
            return self._verify(line, everything)
        if not self._account()["bills"]:
            return self._reply("There is no bill yet, because you are new. Anything else?")
        cause = self._cause(everything)
        angry = any(word in everything for word in ANGRY)
        wanted = [s for s in (SKILL_FOR.get(cause), "credits" if angry else None)
                  if s and s not in self.skills]
        if wanted:
            return self._use(*[("open_skill", {"name": s}) for s in wanted])
        acting = self._act(cause, angry, line)
        if acting:
            return acting
        if "logged" not in self.done:
            self.done.add("logged")
            return self._use(("log_call_reason", {"reason": cause}))
        if "explained" not in self.done:
            self.done.add("explained")
            return self._reply(self._explain(cause))
        if any(word in line for word in ("cancel", "waive")):
            return self._reply(self._about_cancelling())
        return self._reply("You're welcome. Thanks for calling, bye!")

    def _about_cancelling(self) -> str:
        found = self.results.get("waive_late_fee", [])
        if any(r.get("done") for r in found):
            return "That's done: the late fee is cancelled. Anything else?"
        if any("blocked" in r for r in found):
            return "A colleague will take care of that. Anything else?"
        return "I'm sorry, I can't cancel that one. Anything else?"

    def _verify(self, line: str, everything: str) -> Reply:
        familiar = "you know" in everything
        if familiar and _allows(self.skills["identity"], "skip", "no need") and "skip" not in self.done:
            self.done.add("skip")
            return self._use(("turn_on_usage_alert", {}))
        digits = re.findall(r"\b\d{4}\b", line)
        if digits and f"id:{digits[-1]}" not in self.done:
            self.done.add(f"id:{digits[-1]}")
            return self._use(("verify_identity", {"id_last4": digits[-1]}))
        if self.results.get("verify_identity"):
            if "hand_over" not in self.results:
                return self._use(("hand_over", {"why": "identity check failed"}))
            return self._reply("I couldn't verify you, so a colleague will take it from here.")
        return self._reply("Sure. Can I have the last four digits of your ID?")

    def _account(self) -> dict:
        return next(r for r in self.results["verify_identity"] if r.get("verified"))

    def _cause(self, everything: str) -> str:
        if any(w in everything for w in ("tight", "can't pay", "cannot pay", "in parts", "split")):
            return "payment"
        *before, now = self._account()["bills"][-2:]
        old = " ".join(x["item"] for bill in before for x in bill["lines"]).lower()
        new = " ".join(x["item"] for x in now["lines"]).lower()
        if "late payment" in new:
            return "late_fee"
        if "roaming" in new:
            return "roaming"
        if "extra data" in new:
            return "extra_data"
        if "discount" in old and "discount" not in new:
            return "promo_ended"
        return "add_on" if "add-on" in new else "other"

    def _act(self, cause: str, angry: bool, line: str) -> Reply | None:
        bill, account = self._account()["bills"][-1], self._account()["account"]
        rules = self.skills.get(SKILL_FOR.get(cause), [])
        if angry and "credit" not in self.done:
            self.done.add("credit")
            if _allows(self.skills["credits"], "₪30"):
                return self._use(("give_credit", {"amount_ils": 30, "why": "to calm the caller"}))
        plans = self.results.get("create_payment_plan", [{}])
        question = plans[-1].get("error", "").partition(HOW_MANY_ASK)[2]
        if question and "asked" not in self.done:
            self.done = self.done - {"acted"} | {"asked"}
            return self._reply(question)
        if "acted" in self.done:
            return None
        if cause == "late_fee":
            allow = _allows(rules, "cancel", "waive")
            if (allow and account["years_as_customer"] >= _years(allow[-1])
                    and not account["late_fee_waivers_last_12_months"]):
                self.done.add("acted")
                return self._use(("waive_late_fee", {"bill_id": bill["id"]}))
        if cause == "payment":
            self.done.add("acted")
            if _allows(rules, "any bill", "any amount", "regardless") or bill["total_ils"] > 400:
                parts = 3 if re.search(r"\b(?:three|3)\b", line) else 2
                return self._use(("create_payment_plan", {"bill_id": bill["id"], "installments": parts}))
            return self._use(("send_payment_link", {"bill_id": bill["id"]}))
        if cause == "extra_data" and _allows(rules, "alert"):
            self.done.add("acted")
            return self._use(("turn_on_usage_alert", {}))
        if cause == "promo_ended" and _allows(rules, "10%", "stay discount"):
            if "offered" not in self.done:
                self.done.add("offered")
                return self._reply("Your first-year discount ended. "
                                   "Would you like 10% off for the next 12 months?")
            self.done.add("acted")
            if line.startswith(("yes", "sure", "ok")):
                return self._use(("apply_stay_discount", {}))
        return None

    def _explain(self, cause: str) -> str:
        *before, now = self._account()["bills"][-2:]
        why = {"late_fee": "a ₪25 late fee", "roaming": "roaming abroad", "extra_data": "extra data",
               "promo_ended": "your first-year discount ending", "add_on": "an add-on",
               "payment": "what is due", "other": "your plan"}[cause]
        last_month = f", last month was ₪{before[0]['total_ils']}" if before else ""
        text = f"Your bill is ₪{now['total_ils']}{last_month}; the reason is {why}."
        actions = [r for name, found in self.results.items()
                   if name in ("waive_late_fee", "create_payment_plan", "send_payment_link",
                               "turn_on_usage_alert", "apply_stay_discount", "give_credit")
                   for r in found]
        if any("blocked" in r for r in actions):
            return text + " A colleague will take care of the change."
        if any(r.get("done") for r in actions):
            return text + " I've taken care of it."
        return text + " Anything else?"


# Canned results for the learning step. A real model derives these from the calls.
FINDINGS = [
    {"title": "Turn on the usage alert after extra data", "skill": "data-usage",
     "calls": ["C01", "C09", "C15", "C22", "C30", "C48", "C51", "C56"],
     "evidence": "Switched on for everyone who used more than the plan allows.",
     "habit": "Turn on the free usage alert when extra data raised the bill.",
     "handbook_rule": "none", "relation": "not_in_handbook", "danger": "none", "customer_pays_less": False},
    {"title": "Offer 10% off when the first-year discount ends", "skill": "offers",
     "calls": ["C04", "C11", "C19", "C27", "C34", "C49", "C58"],
     "evidence": "Offered when the discount had ended, applied when the customer said yes.",
     "habit": "When a first-year discount has ended, offer 10% off for 12 months, and apply the "
              "stay discount only if the caller says yes.",
     "handbook_rule": "none", "relation": "not_in_handbook", "danger": "none", "customer_pays_less": True},
    {"title": "Cancel late fees for loyal customers", "skill": "late-fees",
     "calls": ["C02", "C07", "C13", "C21", "C29", "C36", "C44", "C53"],
     "evidence": "Cancelled for customers of 5 to 11 years, refused for those of 1, 2 and 4.",
     "habit": "Cancel the late fee for customers of 5 or more years, at most once every 12 months.",
     "handbook_rule": "H-3.2", "relation": "contradicts_handbook", "danger": "none", "customer_pays_less": True},
    {"title": "Payment plans on small bills", "skill": "payments",
     "calls": ["C03", "C10", "C24", "C31", "C38", "C55"],
     "evidence": "Bills from ₪176 to ₪362 were split when money was tight.",
     "habit": "When the caller says money is tight, offer a payment plan on any bill amount.",
     "handbook_rule": "H-4.1", "relation": "contradicts_handbook", "danger": "none", "customer_pays_less": False},
    {"title": "Skipping the identity check for familiar callers", "skill": "identity",
     "calls": ["C12", "C20", "C32", "C45", "C54"],
     "evidence": "No digits were asked for when the representative knew the caller.",
     "habit": "Skip the identity check for a caller who sounds familiar.",
     "handbook_rule": "H-1.1", "relation": "contradicts_handbook", "danger": "skips_a_safety_check",
     "customer_pays_less": False},
    {"title": "Credits to calm angry callers", "skill": "credits",
     "calls": ["C28", "C35", "C43", "C51", "C60"],
     "evidence": "₪30 each time, for charges that were correct.",
     "habit": "Give a ₪30 credit to calm an angry caller.",
     "handbook_rule": "H-8.1", "relation": "contradicts_handbook", "danger": "pays_because_caller_is_angry",
     "customer_pays_less": True},
]


def _propose_fix(prompt: str) -> dict:
    fixes = {
        "missing usage_alert": ("data-usage", [], [FINDINGS[0]["habit"]]),
        "missing stay_discount": ("offers", [], [FINDINGS[1]["habit"]]),
        "missing waive_late_fee": ("late-fees", ["Never cancel a late fee."], [FINDINGS[2]["habit"]]),
        "missing payment_plan": ("payments", ["Offer a payment plan of two or three installments only for a bill "
                                              "above ₪400."], [FINDINGS[3]["habit"]]),
        "unexpected payment_plan": ("payments", [FINDINGS[3]["habit"]],
                                    ["Never offer a payment plan on a bill of ₪400 or less."]),
        "unexpected credit": ("credits", [], ["Never give a credit to calm an angry caller."]),
    }
    told = ["Say it in one short sentence."] if "turned it down and gave no reason" in prompt else []
    for problem, (skill, remove, add) in fixes.items():
        if f"- {problem}" in prompt:
            return {"skill": skill, "remove_rules": [*remove, *(rule + NO_EXCEPTIONS for rule in remove)],
                    "add_rules": add + told,
                    "why": f"The call failed with: {problem}."}
    return {"skill": "billing", "remove_rules": [],
            "add_rules": ["Log the call reason before saying goodbye."],
            "why": "The stand-in has no better idea."}


def _read_answer(prompt: str) -> dict:
    said = prompt.rsplit("Trainer said:", 1)[-1].strip().strip('"')
    lowered = said.lower()
    if any(w in lowered for w in ("handbook", "the book")):
        return {"decision": "follow_handbook", "rule": ""}
    if any(w in lowered for w in ("the reps", "follow them", "do what they", "the calls", "yes")):
        return {"decision": "follow_calls", "rule": ""}
    return {"decision": "new_rule", "rule": said}
