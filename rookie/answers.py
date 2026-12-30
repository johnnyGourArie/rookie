"""Looks over every answer of Rookie before the caller hears it.

A small model offers what it may not give, says that it did something and did not do it, promises that nobody hears
the call, blames a discount that never was, and talks about its own workings. The first time the caller hears nothing,
and the model answers again. If it insists, the program leaves those words out, or a person takes the call."""
from __future__ import annotations

import re

from . import promises
from .config import HEBREW
from .gate import Decision
from .hearing import (
    ABOUT, ABOUT_A_BILL, ABOVE, ASKS, ASKS_FOR_ID, ASKS_INSIDE, ASKS_WHEN, A_NO, BY_MAIL, BY_RULE, CALLS_ABOUT, CAN_NOT,
    ENGLISH, GIVES_ID, HANGS_UP, HELPS_FIRST, HOW_MANY, ID_FIRST, INSIDE, JUST_DIGITS, KNOWS_ABOUT, LIVE_OFFERS, MIGHT,
    MORE_HELP, MY_BILL, NOTHING_COMES, NOTHING_ELSE, NOTHING_MORE, NOT_COVERED, NOT_NOW, NO_HELP, NO_SPLIT, NUMBER_WORD,
    OFFERING, OFFERS, ONLY, PAPERWORK, PARTS, PLAIN_NO, POINTS_BACK, SAYS_BYE, SAYS_NO, SENDS_AWAY, SORRY, SPLITS,
    TAKE_OFF, TOPICS, UNLESS, WISHES, clear_offers, foreign, needs_only_a_yes, not_covered, offers_a_person,
)
from .lines import (
    ACTIONS, AGAINST_RULE, ALSO_ASKED, ANYTHING_ELSE, ASK, ASKED, A_PERSON, BYE, CANNOT_SEE, DO_IT, FORGOTTEN, LEAVE_IT,
    LOOK_AGAIN, NOT_ALLOWED, NOT_DONE, NOT_GRANTED, NOT_HEARD, NOT_HEBREW, NOT_ME, NOT_PRIVATE, NOT_SURE, NO_DATE,
    NO_DISCOUNT, NO_PERSON, NO_REQUEST, NO_RULES, NO_SKILL, NO_TOOL, NO_TRIP, OLD_RULES, OWN_RULE, SAID_ALREADY, SAY_NO,
    SILENCE, TALKS_PAST, TWO_OR_THREE, UNREAD_RULES, WRITTEN_DOWN,
)
from .tools import TOOLS, total


class GiveUp(Exception):
    """It can't go on like this: a person takes the call. The text says why."""


def without_echo(text: str, said: str) -> str:
    """The text without the sentences that the caller has just heard, or half of them."""
    parts = re.findall(r"[^.!?]+[.!?]*\s*|[.!?]+\s*", text.replace(said, ""))
    return "".join(part for part in parts if len(part.split()) < 4 or part.strip(" .!?\n") not in said).strip()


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
        self.cannot_help = self.cannot_help and not self._is_taught()
        person = self.cannot_help and (A_NO.search(words) or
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
        busy = reply.tool_calls or self.account.handed_over or len(self.account.actions) > self.had_done
        if self.or_a_person and not busy and not ASKS_FOR_ID.search(words) and (
                A_NO.search(words) or not self._offers(words)):
            self.trace.log("held_back", text=words, why="leave a caller without both things that they have asked for")
            raise GiveUp("the caller asked for a person")
        ask = fault in (NOT_DONE, NOT_SURE) and not reply.tool_calls        # it says so again, and does not do it
        if ask and (fault == NOT_SURE or instead not in ASK or instead in self.asked):      # a person can
            self.trace.log("held_back", text=words, why=fault[0])
            raise GiveUp("it said it does something, and did not do it")
        if fault and fault != OLD_RULES:    # it insists: the caller hears what comes before that
            self.trace.log("cut", text=words, left_out=words[at:])
            then = [instead] * (fault in (NOT_GRANTED, NOT_PRIVATE))
            offer = fault == NO_RULES and not self.gate.exam
            no = offer and CAN_NOT.search(words[at:])       # with that offer goes a no, or an answer to a wish
            lost = no or offer and self.wants_more
            alone = (self.cannot_help or lost) and not then and A_PERSON[self.language] not in self.told
            if (no or fault in (NO_TOOL, TALKS_PAST)) and not CAN_NOT.search(words[:at]):   # not only a question
                then = [NOT_ME[self.language]]
            no_answer = fault in (AGAINST_RULE, NO_DISCOUNT, NO_TRIP, NO_REQUEST, NO_TOOL, TALKS_PAST)
            more = A_PERSON if alone or no_answer else ANYTHING_ELSE
            then += [more[self.language]] * (not reply.tool_calls)
            self.unheard = fault[1].format(instead) if instead else NOT_HEARD
            if ask:
                then = [ASK[instead][self.language]]
                self.unheard = ASKED.format(then[0], instead)
                self.asked.add(instead)
            words = f"{words[:at]} {' '.join(then)}".strip()
        elif (self.cannot_help or self._says_it_cannot(words)) and not (reply.tool_calls or self.account.handed_over):
            words = self._with_a_way_out(words)
        if self.asked_person > 1 and offers_a_person(words) and not self.gate.exam:
            self.trace.log("held_back", text=words, why="ask for the third time if a person should help")
            raise GiveUp("the caller goes on asking for what it can't do")
        return words, instead

    def _leave_out(self, reply, heard: str) -> None:
        """Takes out the sentences about its own workings, such as "Let me check the payment skill first", unless the
        caller asked about that, and a message that will not come. And after a goodbye, or "No, that's all", it asks for
        nothing more: not "Is there anything else?", and not "Before you go, may I ask why you called today?\""""
        if "$" not in self.heard:           # "The $25 charge is removed", said a real model. Every bill is in shekels
            reply.text = re.sub(r"\$ ?(?=\d)", "₪", reply.text)
        sentences = re.findall(r"(?:[^.!?]|(?<=\d)\.(?=\d))+[.!?]*\s*|[.!?]+\s*", reply.text)    # ₪49.90 is one number
        comes = self.done & {"send_payment_link", "turn_on_usage_alert"} or BY_MAIL.search(self._all_rules())
        sentences = [part for one in sentences for part in NOTHING_COMES.split(one) if part]
        leaves = any(bye.search(heard) for bye in (SAYS_BYE, NOTHING_MORE, HANGS_UP))
        may_know = ASKS_INSIDE.search(heard)
        late = [n for n, one in enumerate(sentences) if leaves and NOT_NOW.search(one)]
        late += [n for n, one in enumerate(sentences) if late and n > late[0] and "?" in one]     # "Was it the bill?"
        late = range(late[0], max(late) + 1) if late else late
        left = [one for n, one in enumerate(sentences)
                if (n not in late or self._offers(one)) and (comes or not NOTHING_COMES.search(one))
                and (may_know or not INSIDE.search(one) and (CAN_NOT.search(one) or not PAPERWORK.search(one)))]
        if len(left) < len(sentences):
            self.trace.log("cut", text=reply.text, left_out="".join(one for one in sentences if one not in left))
            reply.text = "".join(left).strip() or BYE[self.language] * (leaves and not reply.tool_calls)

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
        at, rule = self._splits_too_little(reply.text)
        if rule:
            return at, AGAINST_RULE, None, rule
        at, fault, true = self._untrue(reply)
        if fault:
            return at, fault, None, true
        at, fault, skill, instead = self._empty_promise(reply)
        if not (fault or reply.tool_calls or FORGOTTEN in held_back) and self._forgets_a_yes(reply.text):
            return 0, FORGOTTEN, None, self.agreed
        if not fault and self._talks_past(reply):
            self.cannot_help = True
            return 0, TALKS_PAST, None, A_PERSON[self.language]
        failed = "" if fault else self._nobody_can_check(reply)
        if not failed:
            return at, fault, skill, instead
        if PLAIN_NO.match(reply.text):          # a no that the program understands: the caller hears the rest
            reply.text = PLAIN_NO.sub("", reply.text, count=1)
            return 0, None, None, ""
        return 0, NOT_SURE, None, failed

    def _untrue(self, reply) -> tuple:
        """What a model likes to say and is not so: that nobody hears the call, that it logs a request, that it only
        needs a yes for something it has no tool for, or that a discount has ended or the phone was used abroad, which
        no bill shows. Where that begins, the fault, and what is true. Only on live calls."""
        if self.gate.exam:
            return None, None, ""
        at = promises.says_private(reply.text)
        if at is not None:
            return at, NOT_PRIVATE, WRITTEN_DOWN[self.language]
        acts = {call.name for call in reply.tool_calls} & {"hand_over", *self.gate.policy.actions}
        acts = acts or self.account.handed_over or len(self.account.actions) > self.had_done
        left = any(level != "ask_first" for level in self.blocked.values())         # a colleague will see to that one
        can = {at for at, _ in self._offers(reply.text)}            # "Shall I submit a request to cancel the fee?"
        noted = [] if acts or left else promises.passes_on(reply.text, self._all_rules())
        at = next((at for at in noted if at not in can), None)
        if at is not None:
            self.cannot_help = True             # so it may offer a person now
            wants = any(re.search(WISHES[action], self.heard, re.I) for action in self.gate.policy.actions
                        if action in WISHES and action not in {*self.done, *self.blocked})
            return at, NO_REQUEST, (DO_IT if wants else SAY_NO).format(A_PERSON[self.language])
        at, wants = needs_only_a_yes(reply.text)
        if wants - {"hand_over", *self.gate.policy.actions}:
            self.cannot_help = True
            return at, NO_TOOL, SAY_NO.format(A_PERSON[self.language])
        at = promises.says_when(reply.text, self._all_rules())
        if at is not None:
            asked = ASKS_WHEN.search(self.last_line)
            self.cannot_help = self.cannot_help or bool(asked)
            return at, NO_DATE, CANNOT_SEE.format(A_PERSON[self.language]) if asked else LEAVE_IT
        trip = self.account.was_abroad() or re.search(WISHES["add_travel_bundle"], self.heard, re.I)
        for claims, fault, true in ((promises.says_ended, NO_DISCOUNT, self.account.lost_a_discount()),
                                    (promises.says_abroad, NO_TRIP, trip)):
            at = claims(reply.text) if self.account.verified and not true else None
            if at is not None:
                return at, fault, self.account.what_changed()
        return None, None, ""

    def _all_rules(self) -> str:
        return "\n".join(rule.text for skill in self.skills.values() for rule in skill.rules)

    def _forgets_a_yes(self, text: str) -> bool:
        """"Shall I cancel the fee?" "OK. And my phone is broken." A real model then spoke of the phone only, or asked
        about the fee once more, or said in broken Hebrew that it was cancelled. After a yes it has to do it, or say
        that it can't. "I can't fix phones, but the fee can be cancelled" says no such thing. Two questions may come
        first: the one for the ID, and for a payment plan, in how many parts?"""
        if self.account.handed_over or self.agreed in {"", *self.done, *self.blocked}:
            return False
        if not self.account.verified and ASKS_FOR_ID.search(text):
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

    def _wants_it_off(self) -> bool:
        """"Take it off my bill!", said a caller in Hebrew about an add-on. There is no tool for that, and no rule."""
        return bool(self.account.verified and self.account.has_an_add_on() and TAKE_OFF.search(self.last_line)
                    and "add-on" not in self._all_rules().lower())

    def _talks_past(self, reply) -> bool:
        """The real model then spoke of something else, and asked if it could help with anything more. But the caller
        needs a no, or an offer that helps. "I've taken it off" is a promise, so that one is found before."""
        if self.gate.exam or reply.tool_calls or not self._wants_it_off():
            return False
        text = " ".join([*self.said, reply.text])       # it may have said no already, and then used a tool
        return not (A_NO.search(text) or self._offers(text))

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

    def _offers(self, text: str) -> list:
        """What the text offers, and where. On live calls a list of what Rookie can help with offers nothing. Before the
        ID is right, only live calls are looked at: there "Before I can help you with a payment plan, ..." offers
        nothing, nor does "I can help you with payment options. What are the last four digits of your ID?", and a
        person may always be offered."""
        known, found, offers = self.account.verified, [], OFFERS if self.gate.exam else LIVE_OFFERS
        none = TOPICS if known else HELPS_FIRST if ASKS_FOR_ID.search(text) else ID_FIRST
        for sentence in re.finditer(r"[^.!?]+[.!?]*", text if known or not self.gate.exam else ""):
            if OFFERING.search(sentence[0]) and (self.gate.exam or not none.search(sentence[0])):
                found += [(sentence.start(), action) for action, sounds_like in offers.items()
                          if re.search(sounds_like, sentence[0], re.I) and (known or action != "hand_over")
                          and not self._says_no(action, sentence[0])]
        return found

    def _says_no(self, action: str, sentence: str) -> bool:
        knows = not self.gate.exam and self.gate.policy.actions.get(action) in self.read
        return bool(knows and re.search(SAYS_NO.get(action, r"(?!)"), sentence, re.I))

    def _bad_offer(self, text: str) -> tuple:
        """Where the text offers something it should not, what is wrong with that, and the skill to look at again.
        Rookie needs a tool for what it offers, and must have read the rules since the caller last spoke. Unless it only
        goes on about what it has just offered: "In two or in three parts?" """
        wishes, just_offered = ([], ()) if self.gate.exam else (self._wishes(), self.offered)
        for at, action in self._offers(text):
            skill = self.gate.policy.actions.get(action)
            if skill in self.fresh or action in just_offered and skill in self.read:
                continue
            if action == "hand_over" and not self.wants_person and (self.cannot_help or self._says_it_cannot(text)):
                continue
            if wishes and skill in {*self.read, *wishes}:
                return at, UNREAD_RULES, skill
            if skill in self.read:
                return at, OLD_RULES, skill
            return at, NO_PERSON if action == "hand_over" else NO_RULES, None
        return 0, None, None

    def _splits_too_little(self, text: str) -> tuple:
        """Where the text offers to split the bill, although Rookie's own rule forbids that, and the rule. The small
        model had just read "only for a bill above ₪400. No exceptions", and offered two payments for ₪144: in 5 of 29
        logged calls."""
        no = self._ruled_out("create_payment_plan")
        for sentence in re.finditer(r"[^.!?]+[.!?]*", text if no else ""):
            if MIGHT.search(sentence[0]) and not TOPICS.search(sentence[0]) and any(
                    SPLITS.search(one) and not NO_SPLIT.search(one) for one in PARTS.split(sentence[0])):
                return sentence.start(), no.message
        return None, ""

    def _ruled_out(self, action: str, bill_id: str = "") -> Decision | None:
        """A no from Rookie's own rule, if it says "only for a bill above ₪400", and this bill is lower. An offer names
        no bill, so there it is the highest one that counts. The program knows no number itself: if the rule changes, so
        does this. And if Rookie has also learned "on any bill", nobody here can tell which of the two is right. That
        has to come out in a test call."""
        skill = self.skills.get(self.gate.policy.actions.get(action))
        if self.gate.exam or not (self.account.verified and skill):
            return None
        about = [rule.text for rule in skill.rules if re.search(ABOUT[action], rule.text, re.I)]
        least = [int(found[1]) for found in map(ABOVE.search, about) if found and not UNLESS.search(found.string)]
        bills = [total(bill) for bill in self.account.record["bills"] if bill_id in ("", bill["id"])]
        highest = max(bills, default=0)
        if not about or len(least) < len(about) or highest > min(least) or bill_id and not bills:
            return None
        return Decision(False, "caller", None, OWN_RULE.format(about[0], highest))

    def _undecided(self, call) -> Decision | None:
        """"I can split it into two or three payments. Would you like that?" "Yes, please." In three of three real calls
        Rookie then took three. How many is for the caller to say, so now it has to ask. Once is enough: "As many as
        you can" is an answer too. And for a caller with a new add-on and no late fee, a small model logged "late_fee".
        If the bills speak against the reason like that, it looks at the call once more."""
        if call.name == "log_call_reason" and self.account.verified and not self.looked_again:
            why = str(call.args.get("reason"))
            better = MY_BILL.search(self.heard) and self.account.better_reason(why)
            if better and not re.search(CALLS_ABOUT[why], self.heard, re.I):
                self.looked_again = why
                return Decision(False, "caller", None, LOOK_AGAIN.format(why, better, self.account.what_changed()))
        if call.name != "create_payment_plan" or HOW_MANY.search(self.heard) or self.asked_at not in ("", self.heard):
            return None
        self.asked_at = self.heard
        return Decision(False, "caller", None, TWO_OR_THREE[self.language])

    def _refuses(self, words: str) -> tuple:
        """The words in which Rookie says that it can't, and what the caller has just asked for by name in them. "That's
        for our support team" is a no. "I can transfer you to our support team" is none."""
        parts = [one for one in PARTS.split(words) if CAN_NOT.search(one)
                 or A_NO.search(one) and not re.search(OFFERS["hand_over"], one, re.I)]
        no = " ".join(ONLY.sub("", A_NO.sub("", one)) for one in parts)
        nouns = re.findall(r"(?:\b[הולבשמכ]{1,2})?([^\W\d_]{4,})", self.last_line.lower())    # "והטלפון" is one word
        return no, [word for word in nouns if word in no.lower() and not ENGLISH.search(word)]

    def _says_it_cannot(self, words: str) -> bool:
        """After the bill a caller says "My phone is broken", and Rookie: "I can't send a new phone." If no rule is
        about that, a person may help: Rookie may offer one, or the program does. A no to the late fee comes from a
        rule, so it is an answer. "I can't do that" may be about the bill. So then it has to name what the caller has
        just asked for, or they spoke of a phone and of no bill. Who asks for another way and only hears the same offer
        again has got a no as well."""
        if self._is_taught():
            return False
        no, named = self._refuses(words)
        again = {action for _, action in self._offers(words)} if self.wants_another_way else set()
        if self.wants_another_way and (no or NOTHING_ELSE.search(words) or again and again <= self.offered):
            return True
        if self.gate.exam or not no:
            return False
        if re.search(LIVE_OFFERS["remove_add_on"], no, re.I) or self._wants_it_off():       # no tool can do that
            return True
        if BY_RULE.search(no):
            return False
        new = NOT_COVERED.search(self.last_line)
        if NOT_COVERED.search(no):              # "And my bill?" "I can't send a phone." That is no answer to the bill
            return bool(new or named or not KNOWS_ABOUT.search(self.last_line))
        if KNOWS_ABOUT.search(no):
            return False
        if new and (named or not ABOUT_A_BILL.search(NOT_COVERED.sub(" ", self.last_line))):
            return True
        return self.maybe_not and bool(named or NO_HELP.search(no) or not POINTS_BACK.search(no))

    def _is_taught(self) -> bool:
        """The lists know what no rule is about, a broken phone for example. But anybody can write a rule about it, such
        as "Send them to our shop", and then that is an answer and not a no. The rules are in English. So for a caller
        in Hebrew it counts if Rookie has just read a rule about any such thing."""
        just_read = " ".join(rule.text for name in self.fresh for rule in self.skills[name].rules)
        return bool(not_covered(self._all_rules()) & not_covered(self.last_line)
                    or self.language == "he" and not_covered(just_read))

    def _with_a_way_out(self, words: str) -> str:
        """"I can't cancel your contract. Is there anything else?" leaves the caller alone with it, and Rookie said that
        in seven logged answers. The handbook wants a person then, so the program offers one, in place of any question
        that leads nowhere. Only the one for the ID and a new offer of its own need their answer first. It asks this
        once, and again only if the caller asks for the same thing by name again."""
        question = A_PERSON[self.language]
        no = A_NO.search(words) or self._says_it_cannot(words)
        offers = [one for one in re.findall(r"[^.!?]+[.!?]*", words) if OFFERING.search(one)]
        if not no or any(re.search(OFFERS["hand_over"], one, re.I) for one in offers):      # not "I can't transfer it"
            return words
        if question in self.told and not self._refuses(words)[1]:
            return words
        *before, last = re.findall(r"[^.!?]+[.!?]*(?:\W+$)?", words)
        if ASKS.search(last) and (ASKS_FOR_ID.search(last) or
                                  {action for _, action in self._offers(words)} - self.offered):
            return words
        parts = before if ASKS.search(last) or MORE_HELP.search(last) else [*before, last]
        words = "".join([one for one in parts if not re.search(SENDS_AWAY, one, re.I)] or parts)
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
        at, actions = (None, ()) if self.gate.exam else promises.empty(reply.text, done, left, self._all_rules())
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
