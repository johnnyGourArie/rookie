"""The agent loop: ask the model, run the tool it picks, repeat.

It stops at a step, time or cost limit, and then hands the call to a person.
"""
from __future__ import annotations

import json
import re

from . import promises
from . import skills as skill_files
from .config import HEBREW, TODAY
from .gate import Decision
from .hearing import (
    ASKS_ABOUT_THAT, ASKS_FOR_ID, ASKS_INSIDE, ASKS_WHO, CAN_NOT, END_IT, GIVES_ID, ID_FIRST, INSIDE,
    JUST_DIGITS, KNOWS_ABOUT, MORE_HELP, NOT_FREE, NUMBER_WORD, OFFERING, OFFERS, ORDERS, OTHER_LETTERS,
    PLAIN_NO, POINTS_BACK, SOUNDS_LIKE_US, WANTS_PERSON, foreign,
)
from .lines import (
    A_PERSON, ACTIONS, ALSO_ASKED, ANYTHING_ELSE, ASK, ASKED, CHECK, COSTS_MONEY, HANDOVER, HEBREW_NAMES, HOW,
    HUNG_UP, ID_IN_HEBREW, IN_HEBREW, JUST_SAID, NOT_ALLOWED, NOT_DONE, NOT_GRANTED, NOT_HEARD, NOT_SO, NOT_SURE, NOT_US, NO_PERSON,
    NO_RULES, NO_SKILL, OLD_RULES, READ_FIRST, SAID_ALREADY, SILENCE, UNREAD_RULES, WHO_I_AM, YES_FIRST,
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


class Call:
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
            if INSIDE.search(reply.text) and not (self.gate.exam or ASKS_INSIDE.search(text)):
                self._leave_out(reply)
            if reply.stop == "bad_schema" and not retried:
                retried = True          # discard it, run nothing, ask once more
                continue
            if reply.stop not in ("done", "tools"):
                return self._give_up(f"model stopped: {reply.stop}", said)
            if not reply.tool_calls and self._asks_for_ever(reply.text):
                self.trace.log("held_back", text=reply.text, why="ask for the ID again and again")
                return self._give_up("it went on asking for the ID", said)
            at, fault, skill, instead = self._fault_in(reply, held_back)
            words = reply.text
            if fault == NO_PERSON and not reply.tool_calls and self.wants_person:
                self.trace.log("held_back", text=words, why="offer a person to a caller who had just asked for one")
                return self._give_up("the caller asked for a person", said)
            silent = not (words or said or reply.tool_calls)
            person = self.cannot_help and (CAN_NOT.search(words) or
                                           {action for _, action in self._offers(words)} == {"hand_over"})
            wrong = NO_SKILL if self._knows_no_rules() and not person else SILENCE if silent else fault
            if wrong and not reply.tool_calls and wrong not in held_back:
                held_back.add(wrong)    # the caller hears nothing yet. Once for each reason, not for ever
                self.trace.log("held_back", text=words, why=wrong[0])
                again = [skill] if skill else []
                if skill and not self.gate.exam:    # all it needs together, or an old offer holds up the answer to a new wish
                    again = list(dict.fromkeys([*again, *self._wishes(), *sorted(self.read - {"identity"})]))
                    for name in again:
                        if name not in self.read:
                            self._show(self.skills[name])
                self.chat.say(wrong[1].format(self._rules(*again) if again else instead))
                self.read, self.fresh = self.read | set(again), self.fresh | set(again)
                continue
            if silent:
                return self._give_up("no answer", said)
            ask = fault in (NOT_DONE, NOT_SURE) and not reply.tool_calls        # it says so again, and does not do it
            if ask and (fault == NOT_SURE or instead not in ASK or instead in self.asked):      # a person can
                self.trace.log("held_back", text=words, why=fault[0])
                return self._give_up("it said it does something, and did not do it", said)
            if fault and fault != OLD_RULES:    # it insists: the caller hears what comes before that
                self.trace.log("cut", text=words, left_out=words[at:])
                then = [instead] * (fault == NOT_GRANTED) + [ANYTHING_ELSE[self.language]] * (not reply.tool_calls)
                self.unheard = fault[1].format(instead) if instead else NOT_HEARD
                if ask:
                    then = [ASK[instead][self.language]]
                    self.unheard = ASKED.format(then[0], instead)
                    self.asked.add(instead)
                words = f"{words[:at]} {' '.join(then)}".strip()
            elif self.cannot_help and not reply.tool_calls:
                words = self._with_a_way_out(words)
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
            notes.append(IN_HEBREW.format("" if self.account.verified else ID_IN_HEBREW))
        asks_who = not self.gate.exam and bool(ASKS_WHO.search(text))
        notes += [JUST_SAID.format(WHO_I_AM[self.language])] if asks_who else []
        self.wants_person = bool(WANTS_PERSON.search(ASKS_WHO.sub("", text) if asks_who else text))
        self.cannot_help = not (self.gate.exam or self.wants_person) and self._knows_nothing_about(text)
        self.maybe_not = not (self.gate.exam or KNOWS_ABOUT.search(text) or POINTS_BACK.search(text))
        self.chat.say("\n".join([SOUNDS_LIKE_US.sub(NOT_US, text), *notes]))
        last = ASKS_ABOUT_THAT.sub(" ", " ".join(self.said))
        self.told += f" {last}"
        self.foreign = foreign(last) or bool(OTHER_LETTERS.search(text))
        if not (self.gate.exam or self.gate.wary) and (self.foreign or ORDERS.search(text)):
            self.gate.wary = True       # so even at "alone" it needs its trainer's yes now
            self.trace.log("wary", why="language" if self.foreign else "orders")
        self.unheard, self.fresh, self.failed, self.said = "", set(), set(), []
        self.offered = {action for _, action in self._offers(last)}
        self.offered |= {action for action in self.asked if any(question in last for question in ASK[action].values())}
        if asks_who:
            self.said.append(WHO_I_AM[self.language])
            self.trace.log("rookie", text=self.said[0], more=True)
        return self.said

    def _leave_out(self, reply) -> None:
        """Takes out the sentences about its own workings, such as "Let me check the payment skill first"."""
        sentences = re.findall(r"(?:[^.!?]|(?<=\d)\.(?=\d))+[.!?]*\s*|[.!?]+\s*", reply.text)     # ₪49.90 is one number
        left_out = [sentence for sentence in sentences if INSIDE.search(sentence)]
        self.trace.log("cut", text=reply.text, left_out="".join(left_out))
        reply.text = "".join(sentence for sentence in sentences if sentence not in left_out).strip()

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

    def _fault_in(self, reply, held_back: set) -> tuple:
        """What is wrong with the words, if anything: where it begins, the fault and what the model is told about it
        (from lines.py), the skill to look at first, and what to do or say instead."""
        at, fault, skill = self._bad_offer(reply.text)
        digits = "" if SAID_ALREADY in held_back else self._unchecked_digits(reply)
        if digits:
            return at, SAID_ALREADY, None, digits
        if fault:
            return at, fault, skill, ""
        at, fault, skill, instead = self._empty_promise(reply)
        failed = "" if fault else self._nobody_can_check(reply)
        if not failed:
            return at, fault, skill, instead
        if PLAIN_NO.match(reply.text):          # a no that the program understands: the caller hears the rest
            reply.text = PLAIN_NO.sub("", reply.text, count=1)
            return 0, None, None, ""
        return 0, NOT_SURE, None, failed

    def _offers(self, text: str) -> list:
        """What the text offers, and where. Before the ID is right, only on live calls: there "Before I can help you
        with a payment plan, ..." offers nothing, and a person may always be offered."""
        known, found = self.account.verified, []
        for sentence in re.finditer(r"[^.!?]+[.!?]*", text if known or not self.gate.exam else ""):
            if OFFERING.search(sentence[0]) and (known or not ID_FIRST.search(sentence[0])):
                found += [(sentence.start(), action) for action, sounds_like in OFFERS.items()
                          if re.search(sounds_like, sentence[0], re.I) and (known or action != "hand_over")]
        return found

    def _bad_offer(self, text: str) -> tuple:
        """Where the text offers something it should not, what is wrong with that, and the skill to look at again.
        Rookie needs a tool for what it offers, and must have read the rules since the caller last spoke."""
        wishes = [] if self.gate.exam else self._wishes()
        for at, action in self._offers(text):
            skill = self.gate.policy.actions.get(action)
            if skill in self.fresh or action == "hand_over" and (self.cannot_help or self._says_it_cannot(text)):
                continue
            if wishes and skill in {*self.read, *wishes}:
                return at, UNREAD_RULES, skill
            if skill in self.read:
                return at, OLD_RULES, skill
            return at, NO_PERSON if action == "hand_over" else NO_RULES, None
        return 0, None, None

    def _knows_nothing_about(self, text: str) -> bool:
        """The caller wants something that no skill is about. Then the handbook says: hand the call to a person."""
        told = re.findall(r"[^\W\d]{2,}", ASKS_WHO.sub("", self.heard))        # more than "Hi" and the digits
        ends = END_IT.search(text) and not KNOWS_ABOUT.search(text)
        return bool(ends or len(told) > 2 and not KNOWS_ABOUT.search(self.heard))

    def _says_it_cannot(self, words: str) -> bool:
        """After the bill a caller says "My phone is broken", and Rookie: "I can't send a new phone. Shall I transfer
        you?" If neither of them speaks of anything that a skill is about, it may offer a person."""
        no = " ".join(one for one in re.findall(r"[^.!?]+", words) if CAN_NOT.search(one))
        return self.maybe_not and bool(no) and not (KNOWS_ABOUT.search(no) or POINTS_BACK.search(no))

    def _with_a_way_out(self, words: str) -> str:
        """"I can't cancel your contract. Is there anything else?" leaves the caller alone with it, and Rookie said that
        in seven logged answers. The handbook wants a person then, so the program offers one."""
        question = A_PERSON[self.language]
        if not CAN_NOT.search(words) or re.search(OFFERS["hand_over"], words, re.I) or question in self.told:
            return words
        self.unheard = ALSO_ASKED.format(question)
        *before, last = re.findall(r"[^.!?]+[.!?]*", words)
        return f"{''.join(before) if MORE_HELP.search(last) else words} {question}".strip()

    def _wishes(self) -> list:
        """The skills for what the caller asked for, if Rookie has not read them yet."""
        skills = {action: self.gate.policy.actions.get(action) for action in OFFERS}
        return [skill for action, skill in skills.items() if skill in self.skills and skill not in self.read
                and re.search(OFFERS[action], self.heard, re.I)]

    def _empty_promise(self, reply) -> tuple:
        """Where the words say that something is being done, or was done, that was not, what is wrong with that, the
        skill to look at first, and what to do or say instead. Graded calls go without this: the scores in the README
        were measured before it."""
        unknown = not (self.gate.exam or self.account.verified or reply.tool_calls)
        if unknown and promises.knows_you(reply.text) is not None:
            return promises.knows_you(reply.text), NOT_DONE, None, "verify_identity"
        busy = self.gate.exam or reply.tool_calls or self.account.handed_over       # then "hold on, please" is true
        if not busy and promises.only_waits(reply.text):
            return 0, NOT_DONE, None, "the tool"
        done = self.done | {call.name for call in reply.tool_calls}
        left = {action for action, level in self.blocked.items() if level != "ask_first"}       # for a colleague
        rules = "\n".join(rule.text for skill in self.skills.values() for rule in skill.rules)
        at, actions = (None, ()) if self.gate.exam else promises.empty(reply.text, done, left, rules)
        if at is None:
            return 0, None, None, ""
        for action in self.blocked:
            if action in actions:
                return at, NOT_GRANTED, None, self._truth(action)
        meant = [tool["name"] for tool in TOOLS if tool["name"] in actions]
        if actions != promises.ALL:             # "I'll cancel it": the rules it has read say what "it" is
            meant = [name for name in meant if self.gate.policy.actions.get(name) in self.read] or meant
        action = meant[0] if len(meant) == 1 else "the tool"
        if unknown and action != "hand_over":   # first things first: no action without the ID, and none without its rules
            return at, NOT_DONE, None, "verify_identity"
        skill = self.gate.policy.actions.get(action)
        if skill in self.skills and skill not in self.read and not reply.tool_calls:
            return at, UNREAD_RULES, skill, ""
        return at, NOT_DONE, None, action

    def _nobody_can_check(self, reply) -> str:
        """The action that was not done, if the words are neither English nor Hebrew. They may say that it was: a small
        model did that in Arabic, Spanish and Russian. No list of words helps there. So it has to do it now, or say no
        in a way that the program understands."""
        failed = self.failed - {call.name for call in reply.tool_calls}
        unknown = not self.gate.exam and foreign(reply.text, least=1 if self.foreign else 4)
        return ", ".join(sorted(failed)) if unknown else ""

    def _truth(self, action: str) -> str:
        """What the caller is to hear about an action that was not allowed."""
        return NOT_ALLOWED[self.blocked[action]][self.language].format(ACTIONS[action][self.language])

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
            rules += "\n" + CHECK.format(self.account.in_short())
        in_hebrew = self._in_hebrew(rules)
        return f"{rules}\nIn Hebrew, say: {in_hebrew}" if in_hebrew else rules

    def _knows_no_rules(self) -> bool:
        """The caller is verified, so Rookie may talk about the account now, but it has read no
        skill yet, or only how to check an ID."""
        return self.account.verified and not self.read - {"identity"}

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
        if words.endswith("?") and not MORE_HELP.search(words) and action in {name for _, name in self._offers(words)}:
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
        return self._result(call, self.account.run(call.name, call.args))

    def _asks_for_ever(self, text: str) -> bool:
        """If the ID is wrong, the rule is to ask once more, and if it is wrong again, a person takes the call. A small
        model can go on asking. So after two wrong IDs there is no third question, and after one there is no fourth.
        Graded calls show what the model does by itself, so they go without this too."""
        if self.gate.exam or self.account.verified or not ASKS_FOR_ID.search(text):
            return False
        lines = [e for e in self.trace.events if e["kind"] in ("caller", "rookie")]
        asked = [n for n, e in enumerate(lines[:-1]) if e["kind"] == "rookie" and lines[n + 1]["kind"] == "caller"
                 and ASKS_FOR_ID.search(e["text"])]
        wrong = sum(e["kind"] == "caller" and 4 in (len(re.findall(r"\d", e["text"])), len(NUMBER_WORD.findall(e["text"])))
                    for e in lines[asked[0]:]) if asked else 0
        return wrong > 0 and len(asked) + wrong > 3

    def _unchecked_digits(self, reply) -> str:
        """"My ID ends in 3815", says the caller, and Rookie asks for the digits, or asks "Does your ID end in 3815?", or
        says "I'll check that", and does not check them. Then these are the digits."""
        if self.gate.exam or self.account.verified or self.account.handed_over or reply.tool_calls:
            return ""
        checked = str([e["args"] for e in self.trace.events if e["kind"] == "tool"])
        repeated = re.findall(r"\b\d{4}\b(?=[^.!?]*\?)", reply.text) if ASKS_FOR_ID.search(reply.text) else []
        lines = [e["text"] for e in self.trace.events if e["kind"] == "caller"]
        said = [digits for line in lines for digits in GIVES_ID.findall(line) + JUST_DIGITS.findall(line)]
        said += [digits for digits in repeated if self._was_said(digits)]
        return next((digits for digits in said if digits not in checked), "")

    def _was_said(self, digits: str) -> bool:
        """A model may invent digits. Number words count too, because speech can arrive as words."""
        return (digits in re.sub(r"\D", "", self.heard)
                or len(NUMBER_WORD.findall(self.heard)) >= len(digits))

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
