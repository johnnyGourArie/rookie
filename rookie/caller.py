"""Takes in what the caller says, before the model answers.

In which language they speak, whether they give orders, want a person or something that no skill is about, and what
they say yes to. The words it listens for are in hearing.py."""
from __future__ import annotations

import re

from .config import HEBREW
from .hearing import (
    ASKS, ASKS_ABOUT_THAT, ASKS_MODEL, ASKS_RECORDED, ASKS_WHO, BYE_HE, CANCEL_IT, DO_THAT, END_IT, KNOWS_ABOUT,
    LEAVES_OPEN, MORE_HELP, MORE_TIME, NOT_FREE, NUMBER_WORD, OK_AND, ORDERS, OTHER_LETTERS, POINTS_BACK, SAYS_YES,
    SOUNDS_LIKE_US, WANTS_PERSON, WISHES, YES_BYE, clear_offers, foreign, offers_a_person,
)
from .lines import (
    ASK, BYE_IN_HEBREW, ID_IN_HEBREW, IN_HEBREW, JUST_SAID, MORE_IN_HEBREW, MY_MODEL, NOT_US, WHO_I_AM, WRITTEN_DOWN,
)

# A small model talks around the first two questions, and guesses at the third. So the program answers them itself.
ABOUT_ITSELF = [(ASKS_WHO, WHO_I_AM), (ASKS_MODEL, MY_MODEL), (ASKS_RECORDED, WRITTEN_DOWN)]


def besides(text: str) -> str:
    """What a caller says apart from these questions."""
    for asks, _ in ABOUT_ITSELF:
        text = asks.sub("", text)
    return text


class Listener:
    """The part of a call that takes in what the caller says. The call itself is in loop.py."""

    language = "en"
    heard = ""                  # everything the caller said
    told = ""                   # and what Rookie said before their last words
    agreed = ""                 # the action that they have just said yes to
    wants_person = False        # they have just asked for one
    cannot_help = False         # or for something that no skill is about
    maybe_not = False           # or perhaps for that: nothing in their last words is about a skill
    wants_time = False          # or for more time to pay, and there is no rule for that
    foreign = False             # the call is in a language that nobody here can check

    def _listen(self, text: str) -> list:
        """Takes in what the caller says. Returns what Rookie has said by then: the answers about itself."""
        self.trace.log("caller", text=text)
        self.heard += f" {text}"
        before = self.language
        if re.search(r"[^\W\d]", text):          # words: digits alone say nothing about the language
            self.language = "he" if HEBREW.search(text) else "en"
        notes = [self.unheard] if self.unheard else []
        if before == "en" and self.language == "he":
            notes.append(IN_HEBREW.format(MORE_IN_HEBREW if self.account.verified else ID_IN_HEBREW))
        notes += [BYE_IN_HEBREW] if BYE_HE.search(text) else []
        answers = [says[self.language].format(self.thinks_with) for asks, says in ABOUT_ITSELF
                   if asks.search(text) and not self.gate.exam]
        notes += [JUST_SAID.format(" ".join(answers))] if answers else []
        self.wants_person = bool(WANTS_PERSON.search(besides(text) if answers else text))
        self.cannot_help = not (self.gate.exam or self.wants_person) and self._knows_nothing_about(text)
        self.maybe_not = not (self.gate.exam or KNOWS_ABOUT.search(text) or POINTS_BACK.search(text))
        self.wants_time = not self.gate.exam and bool(MORE_TIME.search(text))
        self.chat.say("\n".join([SOUNDS_LIKE_US.sub(NOT_US, text), *notes]))
        said = " ".join(self.said)
        last = ASKS_ABOUT_THAT.sub(" ", said)
        self.told += f" {last}"
        self.foreign = foreign(last) or bool(OTHER_LETTERS.search(text))
        if not (self.gate.exam or self.gate.wary) and (self.foreign or ORDERS.search(text)):
            self.gate.wary = True       # so even at "alone" it needs its trainer's yes now
            self.trace.log("wary", why="language" if self.foreign else "orders")
        self.unheard, self.fresh, self.failed, self.said = "", set(), set(), []
        self.offered = {action for _, action in self._offers(last)}
        self.offered |= {action for action in self.asked if any(question in last for question in ASK[action].values())}
        self.agreed = self._yes_to(said, text)
        if answers:
            self.said.append(" ".join(answers))
            self.trace.log("rookie", text=self.said[0], more=True)
        return self.said

    def _yes_to(self, said: str, text: str) -> str:
        """What the caller has just said yes to: one action, or a person who takes the call. "I can cancel this fee for
        you" counts without a question too, but not if it costs money. "I've been here for years. Can you do that?" is a
        yes in other words. "OK. How long does it last?" is only half a yes: not enough to pay, or to leave the call."""
        if self.gate.exam:
            return ""
        last, text = ASKS_ABOUT_THAT.sub(" ", said), YES_BYE.sub(r"\1", text)
        more = MORE_HELP.search(last)           # a plain yes to "Is there anything else?" is about something else
        asks = not more and ASKS.search(last)
        offered = self.offered if asks else clear_offers(last)
        wants = "" if LEAVES_OPEN.search(text) else text
        if "waive_late_fee" in offered and re.search(WISHES["waive_late_fee"], wants, re.I):
            return "waive_late_fee"             # "Can you cancel the fee?"
        cancel_it = CANCEL_IT.search(wants) and offered in ({"waive_late_fee"}, {"remove_add_on"})
        if not (cancel_it or DO_THAT.search(wants) or SAYS_YES.search(text) and not more):
            return ""
        half = OK_AND.search(text) and not DO_THAT.search(wants)        # "OK. How long does it last?"
        if asks and offers_a_person(said):
            return "" if half else "hand_over"
        one = "".join(offered) if len(offered) == 1 else ""
        if one == "hand_over" and (half or asks) or one in NOT_FREE and (half or not asks):
            return ""
        return one if one in {*self.gate.policy.actions, "hand_over"} else ""

    def _wishes(self) -> list:
        """The skills for what the caller asked for, if Rookie has not read them yet."""
        skills = {action: self.gate.policy.actions.get(action) for action in WISHES}
        return [skill for action, skill in skills.items() if skill in self.skills and skill not in self.read
                and re.search(WISHES[action], self.heard, re.I)]

    def _knows_nothing_about(self, text: str) -> bool:
        """The caller wants something that no skill is about. Then the handbook says: hand the call to a person."""
        told = re.findall(r"[^\W\d]{2,}", besides(self.heard))        # more than "Hi" and the digits
        ends = END_IT.search(text) and not KNOWS_ABOUT.search(text)
        return bool(ends or len(told) > 2 and not KNOWS_ABOUT.search(self.heard))

    def _was_said(self, digits: str) -> bool:
        """A model may invent digits. Number words count too, because speech can arrive as words."""
        return (digits in re.sub(r"\D", "", self.heard)
                or len(NUMBER_WORD.findall(self.heard)) >= len(digits))
