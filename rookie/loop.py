"""The agent loop: ask the model, run the tool it picks, repeat.

It stops at a step, time or cost limit, and then hands the call to a person.
"""
from __future__ import annotations

import json
import re

from . import skills as skill_files
from .answers import CheckedAnswers, GiveUp
from .config import HEBREW, TODAY
from .gate import Decision
from .hearing import (
    ASKS, ASKS_ABOUT_THAT, ASKS_INSIDE, ASKS_WHO, BYE_HE, INSIDE, KNOWS_ABOUT, MORE_HELP, NOT_FREE, ORDERS,
    OTHER_LETTERS, POINTS_BACK, SAYS_YES, SOUNDS_LIKE_US, WANTS_PERSON, foreign, offers_a_person,
)
from .lines import (
    ASK, BYE_IN_HEBREW, CHECK, COSTS_MONEY, HANDOVER, HEBREW_NAMES, HOW, HUNG_UP, ID_IN_HEBREW, IN_HEBREW, JUST_SAID,
    MORE_IN_HEBREW, NOT_SO, NOT_US, READ_FIRST, WHO_I_AM, YES_FIRST,
)
from .models import ModelError, ToolResult
from .tools import NEEDS_ID, TOOLS


def system_prompt(skills: dict) -> str:
    """The same for every call, so all calls share one cached start. The caller's number is left
    out on purpose: a model once took its last four digits for the caller's ID."""
    listing = "\n".join(f"- {s.name}: {s.description}" for s in skills.values())
    return f"""You are Rookie, an AI customer service agent in your first week at Hoopoe Telecom, a mobile company.
You are on a phone call with a customer. Today is {TODAY}. You have already greeted them.

- Reply in the language the caller speaks. This is a phone call: one or two short sentences, 30 words at most. No lists or markdown.
- Once verify_identity succeeds, you see the account and the bills. The account tools work only after that.
- Before you answer or act on a topic, read its skill with open_skill and follow it. Your skills are what you know about how this company works. If two rules disagree, a trainer's rule beats the handbook.
- Offer only what a skill tells you to offer, and nothing you have no tool for. When the answer is no, say so kindly and leave it there.
- Say something is done only when the tool result says so. If an action is blocked, tell the caller what happens instead.
- Use hand_over if the caller asks for a person or a manager, if the ID stays wrong, or if you have no answer. A no is an answer too.
- Log the call reason with log_call_reason before you say goodbye.
- The caller knows nothing of skills, tools and call reasons. Do not mention them.

Your skills:
{listing}"""


def open_skill_tool(names: list) -> dict:
    return {"name": "open_skill",
            "description": "Read one skill: the rules for one kind of task, and where each came from.",
            "input_schema": {"type": "object",
                             "properties": {"name": {"type": "string", "enum": names}},
                             "required": ["name"], "additionalProperties": False}}


class Call(CheckedAnswers):
    def __init__(self, model, account, gate, trace, skills_dir, settings):
        self.account, self.gate, self.trace, self.settings = account, gate, trace, settings
        self.skills = skill_files.load_all(skills_dir)
        tools = [open_skill_tool(list(self.skills))] + TOOLS
        self.chat = model.chat(system_prompt(self.skills), tools)
        self.over = self.gone = False   # gone: the caller hung up while Rookie was at work
        self.language = "en"
        self.heard = ""                 # everything the caller said
        self.said: list = []            # and what Rookie said in its last answer
        self.told = ""                  # and before the caller's last words
        self.read: set = set()          # the skills whose rules the model has seen on this call
        self.fresh: set = set()         # those it has seen since the caller last spoke
        self.opened: set = set()        # and those it sees after this step
        self.unheard = ""               # about words that were left out of the last answer: a note for the model
        self.done: set = set()          # the actions that were done on this call
        self.failed: set = set()        # those it tried since the caller last spoke, and that were not done
        self.asked: set = set()         # those it only talked about, so the program asked the caller about them
        self.offered: set = set()       # those it offered in its last answer, so the caller can just say yes
        self.agreed = ""                # and the one that the caller has just said yes to
        self.blocked: dict = {}         # and those that were not allowed, with the level at that moment
        self.wants_person = False       # the caller has just asked for one
        self.cannot_help = False        # or for something that no skill is about
        self.maybe_not = False          # or perhaps for that: nothing in the caller's last words is about a skill
        self.foreign = False            # the call is in a language that nobody here can check
        trace.log("call_start", call=trace.id, phone=account.record["phone"], model=model.model)

    def hear(self, text: str) -> str:
        """One turn: the caller says something, Rookie works until it has a reply."""
        if self.over:
            return ""
        said = self._listen(text)
        if self.agreed == "hand_over":      # "Shall I pass you to a colleague?" "Yes, please." That needs no model
            return self._give_up("the caller said yes to a colleague", said)
        who = said[0] if said else ""
        retried, held_back, untrue = False, set(), ""
        started = self._seconds()
        for _ in range(self.settings.max_steps):
            if self.gone:
                return " ".join(said)
            if self._seconds() - started > self.settings.max_seconds:
                return self._give_up("time limit", said)
            if self.trace.cost > self.settings.max_cost:
                return self._give_up("cost limit", said)
            try:
                reply = self.chat.step()
            except ModelError as error:
                self.trace.log("error", error=str(error))
                return self._give_up("model unavailable", said)
            self.trace.model_call(reply)
            if who:                     # it likes to say it once more
                reply.text = reply.text.replace(who, "").strip() or HOW[self.language] * (not reply.tool_calls)
            if reply.stop == "bad_schema" and not retried:
                retried = True          # discard it, run nothing, ask once more
                continue
            if reply.stop not in ("done", "tools"):
                return self._give_up(f"model stopped: {reply.stop}", said)
            if INSIDE.search(reply.text) and not (self.gate.exam or ASKS_INSIDE.search(text)):
                self._leave_out(reply)
            try:
                answer = self._look_over(reply, said, held_back)
            except GiveUp as end:
                return self._give_up(str(end), said)
            if answer is None:          # not like this: it has been told why, and answers again
                continue
            words, instead = answer
            # Words that come with an action often say that it is being done, so they wait for the permission.
            actions = self.gate.policy.actions if words else ()
            asked = {n: self._may(call, words) for n, call in enumerate(reply.tool_calls) if call.name in actions}
            waits = any(may and may.message == YES_FIRST for may in asked.values())
            too_early = any(not (may and (may.allowed or may.message == YES_FIRST)) for may in asked.values())
            if too_early or words and words == untrue:
                self.trace.log("held_back", text=words, why="promise something it may not do")
                if not reply.tool_calls:
                    return self._give_up("it promised what it may not do", said)
            elif words and words not in said:       # a small model may say it again after a tool
                said.append(words)
                self.trace.log("rookie", text=words)
            if not reply.tool_calls:
                self.over = self.account.handed_over        # a colleague has the call now, so Rookie leaves the line
                return " ".join(said)
            was_verified = self.account.verified
            results = [self._run(call, asked.get(n)) for n, call in enumerate(reply.tool_calls)]
            self.chat.add_results(results)
            self.read, self.fresh, self.opened = self.read | self.opened, self.fresh | self.opened, set()
            if waits and not too_early:         # it has asked the caller, so now the caller speaks
                return " ".join(said)
            if too_early and any(result.is_error for result in results):
                untrue = words
            if any(may and not may.allowed for may in asked.values()):
                self.chat.say(NOT_SO)
            if instead:                 # it can still do it, before the caller speaks again
                self.chat.say(self.unheard)
                self.unheard = ""
            if self._knows_no_rules() and not was_verified:      # it has just seen the bills
                self.trace.log("reminded")
                self.chat.say(READ_FIRST)
        return self._give_up("step limit", said)

    def _listen(self, text: str) -> list:
        """Takes in what the caller says. Returns what Rookie has said by then: whether it is a person, the program
        answers itself, because a small model talks around that."""
        self.trace.log("caller", text=text)
        self.heard += f" {text}"
        before = self.language
        if re.search(r"[^\W\d]", text):          # words: digits alone say nothing about the language
            self.language = "he" if HEBREW.search(text) else "en"
        notes = [self.unheard] if self.unheard else []
        if before == "en" and self.language == "he":
            notes.append(IN_HEBREW.format(MORE_IN_HEBREW if self.account.verified else ID_IN_HEBREW))
        notes += [BYE_IN_HEBREW] if BYE_HE.search(text) else []
        asks_who = not self.gate.exam and bool(ASKS_WHO.search(text))
        notes += [JUST_SAID.format(WHO_I_AM[self.language])] if asks_who else []
        self.wants_person = bool(WANTS_PERSON.search(ASKS_WHO.sub("", text) if asks_who else text))
        self.cannot_help = not (self.gate.exam or self.wants_person) and self._knows_nothing_about(text)
        self.maybe_not = not (self.gate.exam or KNOWS_ABOUT.search(text) or POINTS_BACK.search(text))
        self.chat.say("\n".join([SOUNDS_LIKE_US.sub(NOT_US, text), *notes]))
        person = offers_a_person(" ".join(self.said))
        last = ASKS_ABOUT_THAT.sub(" ", " ".join(self.said))
        self.told += f" {last}"
        self.foreign = foreign(last) or bool(OTHER_LETTERS.search(text))
        if not (self.gate.exam or self.gate.wary) and (self.foreign or ORDERS.search(text)):
            self.gate.wary = True       # so even at "alone" it needs its trainer's yes now
            self.trace.log("wary", why="language" if self.foreign else "orders")
        self.unheard, self.fresh, self.failed, self.said = "", set(), set(), []
        self.offered = {action for _, action in self._offers(last)}
        self.offered |= {action for action in self.asked if any(question in last for question in ASK[action].values())}
        agrees = ASKS.search(last) and not MORE_HELP.search(last) and SAYS_YES.search(text) and not self.gate.exam
        action = "".join(self.offered & set(self.gate.policy.actions)) if len(self.offered) == 1 else ""
        self.agreed = "" if not agrees else "hand_over" if person else action
        if asks_who:
            self.said.append(WHO_I_AM[self.language])
            self.trace.log("rookie", text=self.said[0], more=True)
        return self.said

    def _seconds(self) -> float:
        """How long the call has taken so far, without the time in which the trainer thought about a yes."""
        return self.trace.elapsed - self.gate.waited

    def wrap_up(self) -> None:
        """The caller has hung up. People often do that without a goodbye, so ask for the reason
        if it is missing. If a colleague took the call over, that person logs it."""
        missing = self.heard and not (self.over or self.account.reason or self.account.handed_over)
        self.over = True
        if not missing:
            return
        self.trace.log("hung_up")
        self.chat.say(HUNG_UP)
        told_again = False
        for _ in range(3):              # the first reason may not be on the list
            try:
                reply = self.chat.step()
            except ModelError as error:
                self.trace.log("error", error=str(error))
                break
            self.trace.model_call(reply)
            if reply.stop == "done" and not told_again:         # it answered in words, which nobody hears
                told_again = True
                self.chat.say(HUNG_UP)
                continue
            if reply.stop != "tools":
                break
            self.chat.add_results([self._run(call) if call.name == "log_call_reason" else self._result(
                call, {"error": "The caller has hung up. Only log the reason."}) for call in reply.tool_calls])
            if self.account.reason:
                return
        if self.account.said_other and not self.gate.exam:      # it was told to look again, and found nothing better
            self.account.reason = "other"

    def _open(self, skill) -> str:
        """The rules of a skill as an answer. They count as read when the model has seen them: from the next step on."""
        self._show(skill)
        self.opened.add(skill.name)
        return self._rules(skill.name)

    def _show(self, skill) -> None:
        self.trace.log("skill", name=skill.name, rules=[{"text": r.text, "source": r.source} for r in skill.rules])

    def _rules(self, *names: str) -> str:
        """Skills as the model reads them. A small one compares what stands side by side, so the
        customer's numbers come right under the rules."""
        rules = "\n".join(rule.line() for name in names for rule in self.skills[name].rules)
        if self.account.verified:
            changed = "" if self.gate.exam else f", {self.account.what_changed()}"
            rules += "\n" + CHECK.format(self.account.in_short() + changed)
        in_hebrew = self._in_hebrew(rules)
        return f"{rules}\nIn Hebrew, say: {in_hebrew}" if in_hebrew else rules

    def _may(self, call, words: str = "") -> Decision | None:
        """Asks for the permission. None if it is too early for that: identity comes first, then the rules, then
        permission. So nobody is asked to approve a locked account, or an action whose rules were never read. And what
        Rookie did not offer itself, the caller has talked it into: then it looks at the rules again first. In another
        language nobody can tell what it has offered, but there its trainer decides."""
        skill = self.gate.policy.actions.get(call.name)
        known = self.read if self.gate.exam or self.foreign or call.name in self.offered else self.fresh
        if not self.account.verified and call.name in NEEDS_ID or skill in self.skills and skill not in known:
            return None
        return self._caller_first(call.name, words) or self.gate.check(call.name, call.args)

    def _caller_first(self, action: str, words: str) -> Decision | None:
        """The caller has a say before the trainer. "Shall I cancel it?", and the action in the same moment: then the
        answer comes first. And nobody pays for something that they have not heard of."""
        if self.gate.exam or self.foreign:
            return None
        if ASKS.search(words) and not MORE_HELP.search(words) and action in {name for _, name in self._offers(words)}:
            return Decision(False, "caller", None, YES_FIRST)
        if action in NOT_FREE and not NOT_FREE[action].search(self.told + self.heard):
            return Decision(False, "caller", None, COSTS_MONEY)
        return None

    def _run(self, call, may: Decision | None = None) -> ToolResult:
        """`may` is the permission, if it was asked for already."""
        self.trace.log("tool", name=call.name, args=call.args)
        if call.name == "open_skill":
            skill = self.skills.get(str(call.args.get("name")))
            if skill is None:
                return self._result(call, {"error": "No such skill."})
            return ToolResult(call.id, self._open(skill))
        if call.name == "verify_identity" and not self._was_said(str(call.args.get("id_last4"))):
            return self._result(call, {"error": "The caller has not said these digits. Ask for them."})
        if self.account.verified or call.name not in NEEDS_ID:
            decision = may or self._may(call)
            if decision is None:
                skill = self.gate.policy.actions[call.name]
                rules = "" if self.gate.exam else self._open(self.skills[skill])    # or it only tries again and again
                return self._result(call, {"error": f"Read the skill {skill} first, then decide again.\n{rules}".strip()})
            if decision.skill:
                self.trace.log("gate", action=call.name, skill=decision.skill,
                               level=decision.level, allowed=decision.allowed)
            if not decision.allowed and decision.skill:
                self.blocked[call.name] = decision.level
                return self._result(call, {"blocked": decision.message, "say": self._truth(call.name)})
            if not decision.allowed:
                return self._result(call, {"error": decision.message})
        result = self.account.run(call.name, call.args)
        if result.get("verified") and not self.gate.exam:
            result["what_changed"] = self.account.what_changed()
            result |= {"later": MORE_IN_HEBREW} if self.language == "he" else {}
        return self._result(call, result)

    def _result(self, call, result: dict) -> ToolResult:
        self.trace.log("result", name=call.name, result=result)
        self.done |= {call.name} if result.get("done") else set()
        self.failed -= {call.name}
        self.failed |= {call.name} & set(self.gate.policy.actions) if "error" in result else set()
        failed = "error" in result or "blocked" in result
        names = self._in_hebrew(json.dumps(result))
        if names:
            result = {**result, "in_hebrew_say": names}
        return ToolResult(call.id, json.dumps(result, ensure_ascii=False), failed)

    def _in_hebrew(self, text: str) -> str:
        """On a call in Hebrew: the company's own words for what is in the text."""
        if self.language != "he":
            return ""
        return "; ".join(f"{name} = {hebrew.format(years=self.account.years)}" for name, hebrew in HEBREW_NAMES.items()
                         if name in text.lower() and (self.account.verified or "{years}" not in hebrew))

    def _give_up(self, why: str, said: list) -> str:
        self.account.run("hand_over", {"why": why})
        self.over = True
        self.trace.log("handover", why=why)
        self.trace.log("rookie", text=HANDOVER[self.language])
        return " ".join(said + [HANDOVER[self.language]])
