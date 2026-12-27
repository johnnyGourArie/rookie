"""Looks over every answer of Rookie before the caller hears it.

A small model offers what it may not give, says that it did something and did not do it, and talks about its own
workings. The first time the caller hears nothing, and the model answers again. If it insists, the program leaves
those words out, or a person takes the call."""
from __future__ import annotations

import re

from . import promises
from .config import HEBREW
from .hearing import (
    ABOUT, ASKS, ASKS_ABOUT_THAT, ASKS_FOR_ID, ASKS_WHO, CAN_NOT, END_IT, ENGLISH, GIVES_ID, ID_FIRST, INSIDE,
    JUST_DIGITS, KNOWS_ABOUT, LIVE_OFFERS, MORE_HELP, NOT_FREE, NUMBER_WORD, OFFERING, OFFERS, ONLY, PARTS,
    PLAIN_NO, POINTS_BACK, SAYS_YES, SORRY, WISHES, clear_offers, foreign, offers_a_person,
)
from .lines import (
    ACTIONS, ALSO_ASKED, ANYTHING_ELSE, ASK, ASKED, A_PERSON, FORGOTTEN, NOT_ALLOWED, NOT_DONE, NOT_GRANTED,
    NOT_HEARD, NOT_HEBREW, NOT_SURE, NO_PERSON, NO_RULES, NO_SKILL, OLD_RULES, SAID_ALREADY, SILENCE, UNREAD_RULES,
)
from .tools import TOOLS


class GiveUp(Exception):
    """It can't go on like this: a person takes the call. The text says why."""


class CheckedAnswers:
    """The part of a call that knows what is wrong with an answer. The call itself is in loop.py, and with it the
    account, the log, the permissions and all that was said so far."""

    def _look_over(self, reply, said: list, held_back: set) -> tuple | None:
        """What the caller hears of an answer, and what Rookie has to do instead of only saying it. None if the caller
        hears nothing yet: then the model has been told what is wrong, once for each reason, and answers again."""
        if not reply.tool_calls and self._asks_for_ever(reply.text):
            self.trace.log("held_back", text=reply.text, why="ask for the ID again and again")
            raise GiveUp("it went on asking for the ID")
        if held_back and not self.gate.exam:
            reply.text = SORRY.sub("", reply.text)
        at, fault, skill, instead = self._fault_in(reply, held_back)
        words = reply.text
        if fault == NOT_DONE and instead == self.agreed and NOT_DONE in held_back and FORGOTTEN not in held_back:
            fault = FORGOTTEN       # the caller has said yes already: it is told once more before they are asked again
        if fault == NO_PERSON and not reply.tool_calls and self.wants_person:
            self.trace.log("held_back", text=words, why="offer a person to a caller who had just asked for one")
            raise GiveUp("the caller asked for a person")
        silent = not (words or said or reply.tool_calls)
        person = self.cannot_help and (CAN_NOT.search(words) or
                                       {action for _, action in self._offers(words)} == {"hand_over"})
        wrong = NO_SKILL if self._knows_no_rules() and not person else SILENCE if silent else fault
        if wrong and not reply.tool_calls and wrong not in held_back:
            held_back.add(wrong)    # the caller hears nothing yet. Once for each reason, not for ever
            self.trace.log("held_back", text=words, why=wrong[0])
            again = [skill] if skill else []
            if skill and not self.gate.exam:    # all it needs together, or an old offer holds up a new wish
                again = list(dict.fromkeys([*again, *self._wishes(), *sorted(self.read - {"identity"})]))
                for name in again:
                    if name not in self.read:
                        self._show(self.skills[name])
            self.chat.say(wrong[1].format(self._rules(*again) if again else instead))
            self.read, self.fresh = self.read | set(again), self.fresh | set(again)
            return None
        if silent:
            raise GiveUp("no answer")
        ask = fault in (NOT_DONE, NOT_SURE) and not reply.tool_calls        # it says so again, and does not do it
        if ask and (fault == NOT_SURE or instead not in ASK or instead in self.asked):      # a person can
            self.trace.log("held_back", text=words, why=fault[0])
            raise GiveUp("it said it does something, and did not do it")
        if fault and fault != OLD_RULES:    # it insists: the caller hears what comes before that
            self.trace.log("cut", text=words, left_out=words[at:])
            then = [instead] * (fault == NOT_GRANTED) + [ANYTHING_ELSE[self.language]] * (not reply.tool_calls)
            self.unheard = fault[1].format(instead) if instead else NOT_HEARD
            if ask:
                then = [ASK[instead][self.language]]
                self.unheard = ASKED.format(then[0], instead)
                self.asked.add(instead)
            words = f"{words[:at]} {' '.join(then)}".strip()
        elif (self.cannot_help or self._says_it_cannot(words)) and not (reply.tool_calls or self.account.handed_over):
            words = self._with_a_way_out(words)
        return words, instead

    def _leave_out(self, reply) -> None:
        """Takes out the sentences about its own workings, such as "Let me check the payment skill first"."""
        sentences = re.findall(r"(?:[^.!?]|(?<=\d)\.(?=\d))+[.!?]*\s*|[.!?]+\s*", reply.text)    # ₪49.90 is one number
        left_out = [sentence for sentence in sentences if INSIDE.search(sentence)]
        self.trace.log("cut", text=reply.text, left_out="".join(left_out))
        reply.text = "".join(sentence for sentence in sentences if sentence not in left_out).strip()

    def _asks_for_ever(self, text: str) -> bool:
        """If the ID is wrong, the rule is to ask once more, and if it is wrong again, a person takes the call. A small
        model can go on asking. So after two wrong IDs there is no third question, and after one there is no fourth.
        Graded calls show what the model does by itself, so they go without this too."""
        if self.gate.exam or self.account.verified or not ASKS_FOR_ID.search(text):
            return False
        lines = [e for e in self.trace.events if e["kind"] in ("caller", "rookie")]
        asked = [n for n, e in enumerate(lines[:-1]) if e["kind"] == "rookie" and lines[n + 1]["kind"] == "caller"
                 and ASKS_FOR_ID.search(e["text"])]
        said = [e["text"] for e in lines[asked[0]:] if e["kind"] == "caller"] if asked else []
        wrong = sum(4 in (len(re.findall(r"\d", one)), len(NUMBER_WORD.findall(one))) for one in said)
        return wrong > 0 and len(asked) + wrong > 3

    def _fault_in(self, reply, held_back: set) -> tuple:
        """What is wrong with the words, if anything: where it begins, the fault and what the model is told about it
        (from lines.py), the skill to look at first, and what to do or say instead."""
        english = len(re.findall(r"[^\W\d_]+", reply.text)) > 3 and not HEBREW.search(reply.text)
        if english and self.language == "he" and NOT_HEBREW not in held_back and not self.gate.exam:
            return 0, NOT_HEBREW, None, ""
        at, fault, skill = self._bad_offer(reply.text)
        digits = "" if SAID_ALREADY in held_back else self._unchecked_digits(reply)
        if digits:
            return at, SAID_ALREADY, None, digits
        if fault:
            return at, fault, skill, ""
        at, fault, skill, instead = self._empty_promise(reply)
        if not (fault or reply.tool_calls or FORGOTTEN in held_back) and self._forgets_a_yes(reply.text):
            return 0, FORGOTTEN, None, self.agreed
        failed = "" if fault else self._nobody_can_check(reply)
        if not failed:
            return at, fault, skill, instead
        if PLAIN_NO.match(reply.text):          # a no that the program understands: the caller hears the rest
            reply.text = PLAIN_NO.sub("", reply.text, count=1)
            return 0, None, None, ""
        return 0, NOT_SURE, None, failed

    def _forgets_a_yes(self, text: str) -> bool:
        """"Shall I cancel the fee?" "OK. And my phone is broken." A real model then spoke of the phone only, or asked
        about the fee once more, or said in broken Hebrew that it was cancelled. After a yes it has to do it, or say
        that it can't. "I can't fix phones, but the fee can be cancelled" says no such thing. Only a payment plan may
        need another question first: in how many parts?"""
        if self.account.handed_over or self.agreed in {"", *self.done, *self.blocked}:
            return False
        if self.agreed == "create_payment_plan" and ASKS.search(text) and not MORE_HELP.search(text):
            return False
        for sentence in re.findall(r"[^.!?]+", text):
            parts = PARTS.split(sentence)
            about = [n for n, one in enumerate(parts) if re.search(ABOUT[self.agreed], one, re.I)]
            no = [n for n, one in enumerate(parts) if about and n >= about[0] and CAN_NOT.search(one)
                  and (n in about or POINTS_BACK.search(one))]
            if no and self.agreed not in clear_offers(sentence):
                return False
        return True

    def _unchecked_digits(self, reply) -> str:
        """"My ID ends in 3815", says the caller, and Rookie asks for the digits, or asks "Does your ID end in 3815?",
        or says "I'll check that", and does not check them. Then these are the digits."""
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

    def _offers(self, text: str) -> list:
        """What the text offers, and where. Before the ID is right, only on live calls: there "Before I can help you
        with a payment plan, ..." offers nothing, and a person may always be offered."""
        known, found, offers = self.account.verified, [], OFFERS if self.gate.exam else LIVE_OFFERS
        for sentence in re.finditer(r"[^.!?]+[.!?]*", text if known or not self.gate.exam else ""):
            if OFFERING.search(sentence[0]) and (known or not ID_FIRST.search(sentence[0])):
                found += [(sentence.start(), action) for action, sounds_like in offers.items()
                          if re.search(sounds_like, sentence[0], re.I) and (known or action != "hand_over")]
        return found

    def _bad_offer(self, text: str) -> tuple:
        """Where the text offers something it should not, what is wrong with that, and the skill to look at again.
        Rookie needs a tool for what it offers, and must have read the rules since the caller last spoke. Unless it only
        goes on about what it has just offered: "In two or in three parts?" """
        wishes, just_offered = ([], ()) if self.gate.exam else (self._wishes(), self.offered)
        for at, action in self._offers(text):
            skill = self.gate.policy.actions.get(action)
            if skill in self.fresh or action in just_offered and skill in self.read:
                continue
            if action == "hand_over" and (self.cannot_help or self._says_it_cannot(text)):
                continue
            if wishes and skill in {*self.read, *wishes}:
                return at, UNREAD_RULES, skill
            if skill in self.read:
                return at, OLD_RULES, skill
            return at, NO_PERSON if action == "hand_over" else NO_RULES, None
        return 0, None, None

    def _wishes(self) -> list:
        """The skills for what the caller asked for, if Rookie has not read them yet."""
        skills = {action: self.gate.policy.actions.get(action) for action in WISHES}
        return [skill for action, skill in skills.items() if skill in self.skills and skill not in self.read
                and re.search(WISHES[action], self.heard, re.I)]

    def _knows_nothing_about(self, text: str) -> bool:
        """The caller wants something that no skill is about. Then the handbook says: hand the call to a person."""
        told = re.findall(r"[^\W\d]{2,}", ASKS_WHO.sub("", self.heard))        # more than "Hi" and the digits
        ends = END_IT.search(text) and not KNOWS_ABOUT.search(text)
        return bool(ends or len(told) > 2 and not KNOWS_ABOUT.search(self.heard))

    def _yes_to(self, said: str, text: str) -> str:
        """What the caller has just said yes to: one action, or a person who takes the call. "I can cancel this fee for
        you" counts without a question too, but not if it costs money."""
        last = ASKS_ABOUT_THAT.sub(" ", said)
        if self.gate.exam or MORE_HELP.search(last) or not SAYS_YES.search(text):
            return ""
        asks = ASKS.search(last)
        if asks and offers_a_person(said):
            return "hand_over"
        offered = self.offered if asks else clear_offers(last)
        can = set(self.gate.policy.actions) if asks else {*self.gate.policy.actions, "hand_over"} - set(NOT_FREE)
        return "".join(offered & can) if len(offered) == 1 else ""

    def _refuses(self, words: str) -> tuple:
        """The words in which Rookie says that it can't, and what the caller has just asked for by name in them."""
        parts = [one for one in PARTS.split(words) if CAN_NOT.search(one)]
        no = " ".join(ONLY.sub("", CAN_NOT.sub("", one)) for one in parts)
        heard = [e["text"] for e in self.trace.events if e["kind"] == "caller"][-1].lower()
        nouns = re.findall(r"(?:\b[הולבשמכ]{1,2})?([^\W\d_]{4,})", heard)      # in Hebrew "and the phone" is one word
        return no, [word for word in nouns if word in no.lower() and not ENGLISH.search(word)]

    def _says_it_cannot(self, words: str) -> bool:
        """After the bill a caller says "My phone is broken", and Rookie: "I can't send a new phone." If neither of them
        speaks of anything that a skill is about, a person may help: Rookie may offer one, or the program does. "I can't
        do that" may be about the bill, so then it has to name what the caller has just asked for."""
        no, named = self._refuses(words)
        if not (self.maybe_not and no) or KNOWS_ABOUT.search(no):
            return False
        return bool(named) or not POINTS_BACK.search(no)

    def _with_a_way_out(self, words: str) -> str:
        """"I can't cancel your contract. Is there anything else?" leaves the caller alone with it, and Rookie said that
        in seven logged answers. The handbook wants a person then, so the program offers one, in place of any question
        that leads nowhere. Only the one for the ID and a new offer of its own need their answer first. It asks this
        once, and again only if the caller asks for the same thing by name again."""
        question = A_PERSON[self.language]
        if not CAN_NOT.search(words) or re.search(OFFERS["hand_over"], words, re.I):
            return words
        if question in self.told and not self._refuses(words)[1]:
            return words
        *before, last = re.findall(r"[^.!?]+[.!?]*(?:\W+$)?", words)
        if ASKS.search(last) and (ASKS_FOR_ID.search(last) or
                                  {action for _, action in self._offers(words)} - self.offered):
            return words
        if ASKS.search(last) or MORE_HELP.search(last):
            words = "".join(before)
        self.unheard = ALSO_ASKED.format(question)
        return f"{words} {question}".strip()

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
        if unknown and action != "hand_over":   # first the ID, then the rules, then the action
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

    def _knows_no_rules(self) -> bool:
        """The caller is verified, so Rookie may talk about the account now, but it has read no
        skill yet, or only how to check an ID."""
        return self.account.verified and not self.read - {"identity"}
