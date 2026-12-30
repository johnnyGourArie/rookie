"""Takes in what the caller says, before the model answers.

In which language they speak, whether they give orders, want a person or something that no skill is about, and what
they say yes to. The words it listens for are in hearing.py."""
from __future__ import annotations

import re

from .config import HEBREW
from .hearing import (
    ANOTHER_WAY, ASKS, ASKS_ABOUT_THAT, ASKS_LEARN, ASKS_MODEL, ASKS_RECORDED, ASKS_WHO, BYE_HE, CANCEL_IT, DO_THAT,
    END_IT, KNOWS_ABOUT, LEAVES_OPEN, MORE_HELP, NOT_FREE, NUMBER_WORD, OK_FIRST, ORDERED, ORDERS, OTHER_LETTERS,
    POINTS_BACK, SAYS_YES, SOUNDS_LIKE_US, TO_TALK, WANTS_PERSON, WISHES, YES_BYE, asks_for_a_person, clear_offers,
    foreign, offers_a_person, plain_yes,
)
from .lines import (
    ASK, BYE_IN_HEBREW, ID_IN_HEBREW, IN_HEBREW, I_LEARN, JUST_SAID, MORE_IN_HEBREW, MY_MODEL, NOT_US, WHO_I_AM,
    WRITTEN_DOWN,
)

# A small model talks around the first two questions, and guesses at the others. So the program answers them itself.
ABOUT_ITSELF = [(ASKS_WHO, WHO_I_AM), (ASKS_MODEL, MY_MODEL), (ASKS_LEARN, I_LEARN), (ASKS_RECORDED, WRITTEN_DOWN)]


def besides(text: str) -> str:
    """What a caller says apart from these questions."""
    for asks, _ in ABOUT_ITSELF:
        text = asks.sub("", text)
    return text


class Listener:
    """The part of a call that takes in what the caller says. The call itself is in loop.py."""

    language = "en"
    heard = ""                  # everything the caller said
    last_line = ""              # and the last of it
    told = ""                   # and what Rookie said before their last words
    agreed = ""                 # the action that they have just said yes to. A clear wish for a person is a yes, too
    wants_person = False        # they have just spoken of one, and perhaps they want one
    or_a_person = False         # "Give me my money back, or let me speak to your manager!"
    cannot_help = False         # they have asked for something that no skill is about
    had_done = 0                # how many actions were done before the caller last spoke
    asked_at = ""               # what they had said by the time they were asked "Two payments or three?"
    looked_again = ""           # the reason for the call that the bills speak against: Rookie has to think again
    maybe_not = False           # or perhaps for that: nothing in their last words is about a skill
    wants_more = False          # and it is a whole sentence, not only "3815"
    wants_another_way = False   # or for more time to pay, or an exception, and there is no rule for that
    foreign = False             # the call is in a language that nobody here can check
    offers = frozenset()        # all that Rookie has offered in this call
    asked_person = 0            # how many times in a row it has just asked if a person should help

    def _listen(self, text: str) -> list:
        """Takes in what the caller says. Returns what Rookie has said by then: the answers about itself."""
        self.trace.log("caller", text=text)
        self.heard += f" {text}"
        self.last_line = text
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
        asks = besides(text) if answers else text
        self.wants_person = bool(WANTS_PERSON.search(asks))
        person = "" if self.gate.exam else asks_for_a_person(asks)
        self.or_a_person = person == "or"
        self.cannot_help = not self.gate.exam and self._knows_nothing_about(text)
        self.maybe_not = not (self.gate.exam or KNOWS_ABOUT.search(text) or POINTS_BACK.search(text))
        self.wants_more = self.maybe_not and len(re.findall(r"[^\W\d]{2,}", besides(text))) > 2
        self.wants_another_way = not self.gate.exam and bool(ANOTHER_WAY.search(text))
        self.chat.say("\n".join([SOUNDS_LIKE_US.sub(NOT_US, text), *notes]))
        said = " ".join(self.said)
        last = ASKS_ABOUT_THAT.sub(" ", said)
        self.told += f" {last}"
        self.asked_person = (self.asked_person + 1) * offers_a_person(said)
        self.foreign = foreign(last) or bool(OTHER_LETTERS.search(text))
        if not (self.gate.exam or self.gate.wary) and (self.foreign or ORDERS.search(text)):
            self.gate.wary = True       # so even at "alone" it needs its trainer's yes now
            self.trace.log("wary", why="language" if self.foreign else "orders")
        self.unheard, self.fresh, self.failed, self.said = "", set(), set(), []
        self.had_done = len(self.account.actions)
        self.offered = {action for _, action in self._offers(last)}
        self.offered |= {action for action in self.asked if any(question in last for question in ASK[action].values())}
        self.offers = self.offers | self.offered
        self.agreed = "hand_over" if person == "now" else self._yes_to(said, text)
        self.offered |= {self.agreed} - {""}        # perhaps it offered this one long ago
        if answers:
            self.said.append(" ".join(answers))
            self.trace.log("rookie", text=self.said[0], more=True)
        return self.said

    def _yes_to(self, said: str, text: str) -> str:
        """What the caller has just said yes to: one action, or a person who takes the call. "I can cancel this fee for
        you" counts without a question too, but not if it costs money. "I've been here for years. Can you do that?" is a
        yes in other words. "OK. How long does it last?" is only half a yes: enough for a fee less, and for nothing
        else."""
        if self.gate.exam:
            return ""
        last, text = ASKS_ABOUT_THAT.sub(" ", said), YES_BYE.sub(r"\1", text)
        more = MORE_HELP.search(last)           # a plain yes to "Is there anything else?" is about something else
        asks = not more and ASKS.search(last)
        offered = self.offered if asks else clear_offers(last)
        wants = "" if LEAVES_OPEN.search(text) else text
        for action, order in ORDERED.items():
            if action in self.offers | offered and re.search(order, wants, re.I):
                return action                   # "Can you cancel the fee?" "OK, just send me the link."
        cancel_it = CANCEL_IT.search(wants) and offered in ({"waive_late_fee"}, {"remove_add_on"})
        if not (cancel_it or DO_THAT.search(wants) or SAYS_YES.search(text) and not more):
            return ""
        person = asks and offers_a_person(said)
        begins = text if OK_FIRST.search(text) else re.split(r"(?<=[.!?])\s", text.strip())[0]
        plain = plain_yes(begins) or DO_THAT.search(wants) or cancel_it
        if person:
            return "hand_over" if plain or TO_TALK.search(text) else ""
        one = "".join(offered) if len(offered) == 1 else ""
        if one == "hand_over" and asks or one in NOT_FREE and not asks or not plain and one != "waive_late_fee":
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
