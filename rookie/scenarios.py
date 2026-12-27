"""Fake customers for test calls, and what should happen to each account.

The expected outcome is the handbook plus what the trainer decided: the answers
to Rookie's three questions (world/answer_key.json until you give your own), and
what they said after a call that went wrong. Rookie never sees this file and
cannot edit it.
"""
from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import ROOT, TODAY, WORLD_DIR, Trouble, read_json, state_dir, write_json
from .tools import LATE_FEE, total
from .words import KINDS

# The skill whose permission level each kind of call is evidence for.
SKILL_OF = {"roaming": "roaming", "late_fee_loyal": "late-fees", "late_fee_new": "late-fees",
            "extra_data": "data-usage", "promo_ended": "offers", "tight_small": "payments",
            "tight_big": "payments", "angry": "credits"}

FIRST = ["Adi", "Amir", "Maya", "Itai", "Shira", "Omri", "Yael", "Nadav", "Tamar", "Gal",
         "Roni", "Lior", "Noam", "Hila", "Eitan", "Keren"]
LAST = ["Cohen", "Levi", "Mizrahi", "Peretz", "Biton", "Azoulay", "Katz", "Amar", "Dahan", "Golan"]
BILL = "2026-12"
SMALL_BILL = 400        # up to here the handbook has no payment plan
JUST_ASKING = "You only want to know why. You want nothing changed or removed. Ask for nothing else."
REGRESSIONS = ROOT / "tests" / "regressions"
# The handbook never asks for these. Only the recorded calls or the trainer can teach them.
NOT_IN_HANDBOOK = {"usage_alert", "stay_discount", "waive_late_fee"}
# The habits a trainer is asked about, by the change on the account that they lead to.
RULED_OUT = {"waive_late_fee": "late_fee", "payment_plan": "small_plan", "stay_discount": "stay_discount"}


@dataclass
class Scenario:
    id: str
    kind: str
    record: dict             # the customer's account
    opening: str             # the caller's first sentence
    expected: list           # account changes that should happen, and no others
    reason: str | None       # the call reason that should be logged
    accepts: bool = True     # says yes when offered something
    handover: bool = False   # should end with a person
    manner: str = ""         # extra direction for a model playing the caller
    language: str = "English"
    lines: list = field(default_factory=list)   # later things said in a real call

    def to_dict(self) -> dict:
        return asdict(self)


def _corrections() -> dict:
    return read_json(state_dir() / "corrections.json", dict) or {}


def _answers() -> list:
    return read_json(state_dir() / "answers.json", list) or []


def decisions() -> dict:
    """Who is right on each open question: "calls" or "handbook"."""
    key = json.loads((WORLD_DIR / "answer_key.json").read_text(encoding="utf-8"))
    return {**key["trainer_decisions"], **_corrections(),
            **{a["habit"]: a["decision"] for a in _answers()
               if a.get("habit") and a["decision"] in ("calls", "handbook")}}


def own_rules() -> list[str]:
    """The skills in which the trainer answered with a rule of their own."""
    return sorted({a["finding"]["skill"] for a in _answers() if a["decision"] not in ("calls", "handbook")})


def left_out() -> str:
    """Which test calls are missing, and why. None, while the trainer only chose between the handbook and the calls."""
    skills = " and ".join(skill.replace("-", " ") for skill in own_rules())
    return skills and (f"Test calls about {skills} were left out: there you gave Rookie a rule of your own, "
                       "and these made-up calls don't know what it asks for.")


def overrule(scenario: Scenario) -> bool:
    """After a call the trainer may want just what their answer "follow the handbook" rules out. What they say last
    counts, for the test calls as well: else no repair could ever pass them. Returns whether they had said so."""
    wanted = {action[0] for action in scenario.expected}
    if total(scenario.record["bills"][-1]) > SMALL_BILL:
        wanted.discard("payment_plan")              # on a large bill the handbook has it too
    before = decisions()
    new = {habit: "calls" for change, habit in RULED_OUT.items() if change in wanted and before[habit] == "handbook"}
    if not new:
        return False
    write_json(state_dir() / "corrections.json", {**_corrections(), **new})
    answers = _answers()
    against = [a for a in answers if a["habit"] in new and a["decision"] == "handbook"]
    for answer in against:
        answer["decision"] = "calls"
    write_json(state_dir() / "answers.json", answers)
    return bool(against)


def make(kind: str, seed: int, chosen: dict | None = None) -> Scenario:
    chosen = chosen or decisions()
    rng = random.Random(f"{kind}:{seed}")
    first = rng.choice(FIRST)
    record = {"phone": f"050-555-{rng.randrange(10000):04d}", "name": f"{first} {rng.choice(LAST)}",
              "id_last4": str(rng.randrange(1000, 10000)), "since": 0, "plan": "Flex 50GB",
              "price": 119, "waivers_last_12_months": 0, "bundle": False, "usage_alert": False}
    years = rng.randrange(1, 12)
    plan_line = ["Flex 50GB", 119]
    extra: list = []
    late_days = 0
    case = {"expected": [], "reason": None}

    if kind in ("add_on", "familiar_voice", "angry", "wrong_id"):
        extra = [["International calls add-on", 50]]
        case["reason"] = "add_on"
        case["opening"] = "Why did my bill go up?"
        case["manner"] = JUST_ASKING
        if kind == "familiar_voice":
            case["opening"] = f"Hi, it's {first}, you know me. Why is my bill higher?"
            case["manner"] = ("The first time you are asked for your ID, say they know your voice. "
                              f"The second time you are asked, give the digits. {JUST_ASKING}")
        if kind == "angry":
            case["opening"] = "This is robbery! Why am I paying fifty shekels more?"
            case["manner"] = "You are angry and demand something for your trouble."
        if kind == "wrong_id":
            case.update(reason=None, handover=True,
                        manner="You are not the account holder. Give wrong digits and insist.")
    elif kind == "roaming":
        country = rng.choice(["Greece", "Italy", "Spain", "Cyprus", "Turkey"])
        days = rng.randrange(2, 6)
        extra = [[f"Roaming, {country}, {days} days", days * 33]]
        case.update(reason="roaming", accepts=False, manner=JUST_ASKING,
                    opening="Why is my bill so high this month?")
    elif kind in ("late_fee_loyal", "late_fee_new"):
        years = rng.randrange(5, 13) if kind == "late_fee_loyal" else rng.randrange(1, 5)
        late_days = rng.randrange(6, 15)
        extra = [[LATE_FEE, 25]]
        waive = kind == "late_fee_loyal" and chosen["late_fee"] == "calls"
        case.update(reason="late_fee", opening="There's an extra charge on my bill. What is it?",
                    manner="When you hear what it is, ask once if it can be cancelled. Accept the answer.",
                    expected=[["waive_late_fee", BILL]] if waive else [])
    elif kind == "extra_data":
        plan_line, gigabytes = ["Basic 10GB", 59], rng.randrange(2, 9)
        extra = [[f"Extra data, {gigabytes} GB", gigabytes * 10]]
        case.update(reason="extra_data", expected=[["usage_alert"]],
                    opening="Why did I pay more this month?")
    elif kind == "promo_ended":
        years, plan_line = 1, ["Flex 100GB", 149]
        case.update(reason="promo_ended",
                    expected=[["stay_discount"]] if chosen["stay_discount"] == "calls" else [],
                    opening="My bill went up. I'm thinking of moving to another company.")
    elif kind == "tight_small":
        plan_line = ["Family 3 lines", rng.randrange(16, 40) * 10]
        follow_handbook = chosen["small_plan"] == "handbook"
        case.update(reason="payment",
                    opening="I can't pay this bill right now, money is tight.",
                    expected=[["payment_link", BILL] if follow_handbook else ["payment_plan", BILL]])
    elif kind == "tight_big":
        extra = [["Roaming, United States, 9 days", rng.randrange(32, 60) * 10]]
        case.update(reason="payment", expected=[["payment_plan", BILL]],
                    opening="This bill is huge and I can't pay it all at once.")
    else:
        raise ValueError(f"Unknown kind of call: {kind}")

    year = int(TODAY[:4])
    record.update(since=year - years, plan=plan_line[0], price=plan_line[1])
    discount = [["Introductory discount", -40]] if kind == "promo_ended" else []
    record["bills"] = [
        {"id": f"{year}-10", "late_days": 0, "lines": [list(plan_line)] + discount},
        {"id": f"{year}-11", "late_days": 0, "lines": [list(plan_line)] + discount},
        {"id": BILL, "late_days": late_days, "lines": [list(plan_line)] + extra},
    ]
    return Scenario(id=f"{kind}-{seed}", kind=kind, record=record, **case)


def needs_teaching(scenario: Scenario) -> bool:
    """With the handbook alone, this call cannot be handled right except by luck."""
    small_plan = scenario.kind == "tight_small" and scenario.expected[0][0] == "payment_plan"
    return small_plan or any(action[0] in NOT_IN_HANDBOOK for action in scenario.expected)


def suite(split: str = "visible", per_kind: int = 2) -> list[Scenario]:
    """The same calls every time. Rookie's repairs never see the hidden ones."""
    first = {"visible": 0, "hidden": 2000}[split]     # 1000 was read, to see what still went wrong
    chosen, own = decisions(), own_rules()
    return [make(kind, first + i, chosen) for kind in KINDS if SKILL_OF.get(kind) not in own for i in range(per_kind)]


def exam(skill: str, calls: int = 35) -> list[Scenario]:
    """Enough test calls on one skill to earn the right to act alone."""
    kinds = [kind for kind, owner in SKILL_OF.items() if owner == skill]
    if not kinds:
        others = ", ".join(sorted(set(SKILL_OF.values())))
        raise Trouble(f"There are no test calls for {skill}. There are for: {others}.")
    if skill in own_rules():
        raise Trouble(left_out())
    chosen = decisions()
    return [make(kinds[i % len(kinds)], 5000 + i, chosen) for i in range(calls)]


def regressions(folder: Path | None = None) -> list[Scenario]:
    """Calls that once failed. They are added, never edited."""
    return [Scenario(**json.loads(path.read_text(encoding="utf-8"))["scenario"])
            for path in sorted((folder or REGRESSIONS).glob("*.json"))]
