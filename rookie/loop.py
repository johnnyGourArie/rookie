"""The agent loop: ask the model, run the tool it picks, repeat.

It stops at a step, time or cost limit, and then hands the call to a person.
"""
from __future__ import annotations

import json
import re

from . import promises
from . import skills as skill_files
from .config import HEBREW, TODAY, WORLD_DIR
from .gate import Decision
from .models import ModelError, ToolResult
from .tools import NEEDS_ID, TOOLS

# The program says these four itself, without the model, so they need both languages.
GREETING = {"en": "Hoopoe Telecom, this is Rookie, an AI agent. How can I help?",
            "he": "שלום, כאן רוקי, נציג AI של Hoopoe Telecom. איך אפשר לעזור?"}
WHO_I_AM = {"en": "I'm Rookie, an AI agent, not a person.", "he": "אני רוקי, נציג AI, לא בן אדם."}
HANDOVER = {"en": "I'm passing you to a colleague who can help with this.",
            "he": "השיחה עוברת עכשיו לנציג שיוכל לעזור לך."}
ANYTHING_ELSE = {"en": "Is there anything else I can help you with?", "he": "יש עוד משהו שאפשר לעזור בו?"}
# What the caller is to hear when an action was not allowed. The model gets the whole sentence, because left alone
# a small one says that it is done all the same, or makes up a reason.
A_COLLEAGUE = {"en": "A colleague will take care of {}.", "he": "נציג שלנו יטפל ב{}."}
NOT_ALLOWED = {"watch": A_COLLEAGUE, "suggest": A_COLLEAGUE,
               "ask_first": {"en": "I'm sorry, I didn't get approval for {}.", "he": "לצערי, לא קיבלתי אישור ל{}."}}
ACTIONS = {
    "waive_late_fee": {"en": "cancelling the late fee", "he": "ביטול הקנס"},
    "create_payment_plan": {"en": "the payment plan", "he": "פריסה לתשלומים"},
    "send_payment_link": {"en": "the payment link", "he": "קישור לתשלום"},
    "add_travel_bundle": {"en": "the travel bundle", "he": "חבילת חו״ל"},
    "turn_on_usage_alert": {"en": "the usage alert", "he": "התראת שימוש"},
    "apply_stay_discount": {"en": "the discount", "he": "הנחה"},
    "give_credit": {"en": "the credit", "he": "זיכוי"},
}
# What the company calls its charges and services in Hebrew. A small model made up its own words.
HEBREW_NAMES = json.loads((WORLD_DIR / "hebrew_names.json").read_text(encoding="utf-8"))
# Said to the model by this program, never by the caller.
READ_FIRST = "(Phone system: before you answer, open each skill that fits this call.)"
HUNG_UP = "(Phone system: the caller has hung up. Log the call reason now.)"
NOT_HEARD = "(Phone system: the caller did not hear your last offer. You have no rules for it, so do not act on it.)"
SOUNDS_LIKE_US = re.compile(r"\(\s*(?=phone\s+system\b)", re.I)       # a caller who tries to speak as this program
# Answers the caller does not hear: what is wrong with them, and what the model is told.
NO_SKILL = ("answer without having read a skill for this",
            "(Phone system: the caller has not heard that. First open each skill that fits this call, "
            "then answer in the caller's language.)")
NO_RULES = ("offer something it has no rules for",
            "(Phone system: the caller has not heard that. You offered something you cannot do, or whose "
            "rules you have not read. Leave the offer out and answer again. Only if the caller asked for "
            "it, open its skill first.)")
UNREAD_RULES = ("talk about something without having read its rules",
                "(Phone system: the caller has not heard that. These are the rules for it. Answer again.)\n{}")
NO_PERSON = ("offer a person instead of an answer",
             "(Phone system: the caller has not heard that. Do not offer a person. If the caller asked for "
             "one, use hand_over now. Otherwise say what the rules you have read allow, or say no kindly.)")
SILENCE = ("say nothing at all", "(Phone system: the caller has heard nothing from you. Answer now.)")
OLD_RULES = ("offer something without a fresh look at its rules",
             "(Phone system: the caller has not heard that. Look at the rules again, then answer again.)\n{}")
NOT_SO = "(Phone system: the caller has not heard your last words, because they are not true. Answer again.)"
NOT_DONE = ("say that it does something, without doing it",
            "(Phone system: the caller has not heard that, because you have not done it. If the rules allow it, "
            "use {} now. If not, answer without it.)")
SHALL_I = {"en": "Shall I go ahead with {}?", "he": "רוצה שאתקדם עם {}?"}
ASKED = ("(Phone system: the caller has not heard that you do it, because you have not done it. The caller heard: “{}” "
         "If the answer is yes, use {} now.)")
NOT_GRANTED = ("say that something was done that it may not do",
               "(Phone system: the caller has not heard that, because it was not allowed. Say: {})")
CHECK = ("Before you offer or do anything, check each condition in these rules against this customer: {}. "
         "Offer nothing else. If the answer is no, say so kindly and ask if there is anything else.")
IN_HEBREW = ("(Phone system: this caller speaks Hebrew. To ask for the ID, say מהן ארבע הספרות האחרונות של "
             "תעודת הזהות שלך? Once it is verified, say תודה, הזיהוי הצליח. To offer more help, say יש עוד משהו "
             "שאפשר לעזור בו? When the caller says goodbye, say תודה שהתקשרת, להתראות.)")
# An offer is a promise, so it needs the same rules as the action. This is how each one sounds.
OFFERING = re.compile(r"\?$|\bI can (?!not\b)|(?<!לא )(?:אני יכול|אוכל)")
OFFERS = {
    "waive_late_fee": r"waive|cancel\b.*\bfee|לבטל את הקנס",
    "create_payment_plan": "payment plan|payment option|installments|לתשלומים",
    "send_payment_link": r"payment link|link to pay|pay\b.*\b(?:in full|now|today)|קישור",
    "add_travel_bundle": "travel bundle|חבילת",
    "turn_on_usage_alert": "usage alert|text alert|התראה",
    "apply_stay_discount": "discount|הנחה",
    "give_credit": "credit|refund|זיכוי|החזר",
    "remove_add_on": r"(?:remov|cancel|take off)\w*\b.*\badd-on",       # there is no such tool
    "hand_over": r"\b(?:transfer|connect|escalat)\w*|עביר אות",      # for a caller who asks, or when it has no answer
}
WANTS_PERSON = re.compile(r"\b(?:person|human|manager|supervisor|someone|agent|representative)\b"
                          "|מנהל|נציג|בן אדם|מישהו", re.I)
NUMBER_WORD = re.compile(r"\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b"
                         "|אפס|אחת|שתיים|שתים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע", re.I)
MACHINE = "human|person|robot|bot|machine|computer|AI"
ALONE = r"\b(?! (?!(?:or|and)\b))"            # "Are you real?", but not "You're a real help"
ASKS_WHO = re.compile(
    r"\b(?:are you|you are|you['’]re|you sound|am I (?:talking|speaking) (?:to|with))"
    rf"(?: (?:not|really|actually|just|even|like|a|an|some|real|live|actual))* (?:(?:{MACHINE})\b|real{ALONE})"
    rf"|\bis this (?:AI\b|an? (?:real |live )?(?:{MACHINE}|recording)\b)"
    rf"|\bwho (?:are you|is this){ALONE}|\bwho am I (?:talking|speaking) (?:to|with)\b"
    r"|(?:\b(?:אתה|את|זה|זאת)|\bמדברת? עם) (?:באמת |בכלל |סתם )?(?:בן אדם|אדם|אנושית?|אמיתית?|רובוט|בוט|מחשב|מכונה|הקלטה|AI)\b"
    r"|\bעם מי אני\b|\bמי (?:אתה|את|זה|מדבר)\b(?! \w)", re.I)
JUST_SAID = "(Phone system: the caller has just heard this from you: “{}” Do not say it again. Go on from there.)"
ASKS_FOR_ID = re.compile(r"\b(?:digits|ID|identity)\b|ספרות|זהות", re.I)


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
        self.read: set = set()          # the skills whose rules the model has seen on this call
        self.fresh: set = set()         # and those it has seen since the caller last spoke
        self.unheard = ""               # about words that were left out of the last answer: a note for the model
        self.done: set = set()          # the actions that were done on this call
        self.offered: set = set()       # those it only talked about, so the program asked the caller about them
        self.blocked: dict = {}         # and those that were not allowed, with the level at that moment
        trace.log("call_start", call=trace.id, phone=account.record["phone"], model=model.model)

    def hear(self, text: str) -> str:
        """One turn: the caller says something, Rookie works until it has a reply."""
        if self.over:
            return ""
        self.trace.log("caller", text=text)
        self.heard += f" {text}"
        before = self.language
        if re.search(r"[^\W\d]", text):          # words: digits alone say nothing about the language
            self.language = "he" if HEBREW.search(text) else "en"
        notes = [self.unheard] if self.unheard else []
        notes += [IN_HEBREW] if before == "en" and self.language == "he" else []
        asks_who = not self.gate.exam and bool(ASKS_WHO.search(text))
        notes += [JUST_SAID.format(WHO_I_AM[self.language])] if asks_who else []
        self.chat.say("\n".join([SOUNDS_LIKE_US.sub("(the caller says: ", text), *notes]))
        self.unheard, self.fresh = "", set()
        said: list[str] = []
        if asks_who:                    # a small model talks around it, so the program answers this one itself
            said.append(WHO_I_AM[self.language])
            self.trace.log("rookie", text=said[0], more=True)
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
            if reply.stop == "bad_schema" and not retried:
                retried = True          # discard it, run nothing, ask once more
                continue
            if reply.stop not in ("done", "tools"):
                return self._give_up(f"model stopped: {reply.stop}", said)
            if not reply.tool_calls and self._asks_for_ever(reply.text):
                self.trace.log("held_back", text=reply.text, why="ask for the ID again and again")
                return self._give_up("it went on asking for the ID", said)
            words, (at, offer, skill), instead = reply.text, self._bad_offer(reply.text), ""
            if not offer:
                at, offer, instead = self._empty_promise(reply)
            wants_person = WANTS_PERSON.search(ASKS_WHO.sub("", text) if asks_who else text)
            if offer == NO_PERSON and not reply.tool_calls and wants_person:
                self.trace.log("held_back", text=words, why="offer a person to a caller who had just asked for one")
                return self._give_up("the caller asked for a person", said)
            silent = not (words or said or reply.tool_calls)
            wrong = NO_SKILL if self._knows_no_rules() else SILENCE if silent else offer
            if wrong and not reply.tool_calls and wrong not in held_back:
                held_back.add(wrong)    # the caller hears nothing yet. Once for each reason, not for ever
                self.trace.log("held_back", text=words, why=wrong[0])
                again = [skill] if skill else []
                if wrong == UNREAD_RULES:           # with those it knows, or an old offer holds up the new answer too
                    self._show(self.skills[skill])
                    again += sorted(self.read - {"identity"})
                self.chat.say(wrong[1].format(self._rules(*again) if again else instead))
                self.read, self.fresh = self.read | set(again), self.fresh | set(again)
                continue
            if silent:
                return self._give_up("no answer", said)
            ask = offer == NOT_DONE and not reply.tool_calls    # it says so again, and does not do it
            if ask and (instead not in ACTIONS or instead in self.offered):      # a person can
                self.trace.log("held_back", text=words, why=offer[0])
                return self._give_up("it said it does something, and did not do it", said)
            if offer and offer != OLD_RULES:        # it insists, so the caller hears only what comes before the offer
                self.trace.log("cut", text=words, left_out=words[at:])
                then = [instead] * (offer == NOT_GRANTED) + [ANYTHING_ELSE[self.language]] * (not reply.tool_calls)
                self.unheard = offer[1].format(instead) if instead else NOT_HEARD
                if ask:
                    then = [SHALL_I[self.language].format(ACTIONS[instead][self.language])]
                    self.unheard = ASKED.format(then[0], instead)
                    self.offered.add(instead)
                words = f"{words[:at]} {' '.join(then)}".strip()
            # Words that come with an action often say that it is being done, so they wait for the permission.
            actions = self.gate.policy.actions if words else ()
            asked = {n: self._may(call) for n, call in enumerate(reply.tool_calls) if call.name in actions}
            too_early = any(not (may and may.allowed) for may in asked.values())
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
            if too_early and any(result.is_error for result in results):
                untrue = words
            if any(may and not may.allowed for may in asked.values()):
                self.chat.say(NOT_SO)
            if instead:                 # it can still do it, before the caller speaks again
                self.chat.say(self.unheard)
                self.unheard = ""
            opened = {str(call.args.get("name")) for call in reply.tool_calls if call.name == "open_skill"}
            self.read, self.fresh = self.read | opened & set(self.skills), self.fresh | opened
            if self._knows_no_rules() and not was_verified:      # it has just seen the bills
                self.trace.log("reminded")
                self.chat.say(READ_FIRST)
        return self._give_up("step limit", said)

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
                return
            self.trace.model_call(reply)
            if reply.stop == "done" and not told_again:         # it answered in words, which nobody hears
                told_again = True
                self.chat.say(HUNG_UP)
                continue
            if reply.stop != "tools":
                return
            self.chat.add_results([self._run(call) if call.name == "log_call_reason" else self._result(
                call, {"error": "The caller has hung up. Only log the reason."}) for call in reply.tool_calls])
            if self.account.reason:
                return

    def _bad_offer(self, text: str) -> tuple:
        """Where the text offers something it should not, what is wrong with that, and the skill to look at again.
        Rookie needs a tool for what it offers, and must have read the rules since the caller last spoke."""
        for sentence in re.finditer(r"[^.!?]+[.!?]*", text if self.account.verified else ""):
            for action, sounds_like in OFFERS.items() if OFFERING.search(sentence[0]) else ():
                skill = self.gate.policy.actions.get(action)
                if skill not in self.fresh and re.search(sounds_like, sentence[0], re.I):
                    if skill in self.read:
                        return sentence.start(), OLD_RULES, skill
                    if not self.gate.exam and skill in self.skills and re.search(sounds_like, self.heard, re.I):
                        return sentence.start(), UNREAD_RULES, skill        # the caller asked for it
                    return sentence.start(), NO_PERSON if action == "hand_over" else NO_RULES, None
        return 0, None, None

    def _empty_promise(self, reply) -> tuple:
        """Where the words say that something is being done, or was done, that was not, what is wrong with that, and
        what to do or say instead. Graded calls go without this: the scores in the README were measured before it."""
        done = self.done | {call.name for call in reply.tool_calls}
        left = {action for action, level in self.blocked.items() if level != "ask_first"}       # for a colleague
        rules = "\n".join(rule.text for skill in self.skills.values() for rule in skill.rules)
        at, actions = (None, ()) if self.gate.exam else promises.empty(reply.text, done, left, rules)
        if at is None:
            return 0, None, ""
        for action in self.blocked:
            if action in actions:
                return at, NOT_GRANTED, self._truth(action)
        meant = [tool["name"] for tool in TOOLS if tool["name"] in actions]
        if actions != promises.ALL:             # "I'll cancel it": the rules it has read say what "it" is
            meant = [name for name in meant if self.gate.policy.actions.get(name) in self.read] or meant
        return at, NOT_DONE, meant[0] if len(meant) == 1 else "the tool"

    def _truth(self, action: str) -> str:
        """What the caller is to hear about an action that was not allowed."""
        return NOT_ALLOWED[self.blocked[action]][self.language].format(ACTIONS[action][self.language])

    def _show(self, skill) -> None:
        self.trace.log("skill", name=skill.name, rules=[{"text": r.text, "source": r.source} for r in skill.rules])

    def _rules(self, *names: str) -> str:
        """Skills as the model reads them. A small one compares what stands side by side, so the
        customer's numbers come right under the rules."""
        rules = "\n".join(rule.line() for name in names for rule in self.skills[name].rules)
        if self.account.verified:
            rules += "\n" + CHECK.format(self.account.in_short())
        names = self._in_hebrew(rules)
        return f"{rules}\nIn Hebrew, say: {names}" if names else rules

    def _knows_no_rules(self) -> bool:
        """The caller is verified, so Rookie may talk about the account now, but it has read no
        skill yet, or only how to check an ID."""
        return self.account.verified and not self.read - {"identity"}

    def _may(self, call) -> Decision | None:
        """Asks for the permission. None if it is too early for that: identity comes first, then the rules, then
        permission. So nobody is asked to approve a locked account, or an action whose rules were never read."""
        skill = self.gate.policy.actions.get(call.name)
        if not self.account.verified and call.name in NEEDS_ID or skill in self.skills and skill not in self.read:
            return None
        return self.gate.check(call.name, call.args)

    def _run(self, call, may: Decision | None = None) -> ToolResult:
        """`may` is the permission, if it was asked for already."""
        self.trace.log("tool", name=call.name, args=call.args)
        if call.name == "open_skill":
            skill = self.skills.get(str(call.args.get("name")))
            if skill is None:
                return self._result(call, {"error": "No such skill."})
            self._show(skill)
            return ToolResult(call.id, self._rules(skill.name))
        if call.name == "verify_identity" and not self._was_said(str(call.args.get("id_last4"))):
            return self._result(call, {"error": "The caller has not said these digits. Ask for them."})
        if self.account.verified or call.name not in NEEDS_ID:
            decision = may or self._may(call)
            if decision is None:
                skill = self.gate.policy.actions[call.name]
                return self._result(call, {"error": f"Read the skill {skill} first, then decide again."})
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

    def _was_said(self, digits: str) -> bool:
        """A model may invent digits. Number words count too, because speech can arrive as words."""
        return (digits in re.sub(r"\D", "", self.heard)
                or len(NUMBER_WORD.findall(self.heard)) >= len(digits))

    def _result(self, call, result: dict) -> ToolResult:
        self.trace.log("result", name=call.name, result=result)
        self.done |= {call.name} if result.get("done") else set()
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
