"""The agent loop: ask the model, run the tool it picks, repeat.

It stops at a step, time or cost limit, and then hands the call to a person.
"""
from __future__ import annotations

import json
import re

from . import skills as skill_files
from .config import HEBREW, TODAY, WORLD_DIR
from .models import ModelError, ToolResult
from .tools import NEEDS_ID, TOOLS

# The program says these two itself, without the model, so they need both languages.
GREETING = {"en": "Hoopoe Telecom, Rookie speaking. How can I help?",
            "he": "שלום, כאן רוקי מ-Hoopoe Telecom. איך אפשר לעזור?"}
HANDOVER = {"en": "I'm passing you to a colleague who can help with this.",
            "he": "השיחה עוברת עכשיו לנציג שיוכל לעזור לך."}
# What the company calls its charges and services in Hebrew. A small model made up its own words.
HEBREW_NAMES = json.loads((WORLD_DIR / "hebrew_names.json").read_text(encoding="utf-8"))
# Said to the model by this program, never by the caller.
READ_FIRST = "(Phone system: before you answer, open each skill that fits this call.)"
NOT_READ = ("(Phone system: the caller has not heard that. First open each skill that fits this call, "
            "then answer in the caller's language.)")
HUNG_UP = "(Phone system: the caller has hung up. Log the call reason now.)"
CHECK = "Before you offer or do anything, check each condition in these rules against this customer: "
IN_HEBREW = ("(Phone system: this caller speaks Hebrew. To ask for the ID, say מהן ארבע הספרות האחרונות של "
             "תעודת הזהות שלך? Once it is verified, say תודה, הזיהוי הצליח. To offer more help, say יש עוד משהו "
             "שאפשר לעזור בו? When the caller says goodbye, say תודה שהתקשרת, להתראות.)")
NUMBER_WORD = re.compile(r"\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b"
                         "|אפס|אחת|שתיים|שתים|שלוש|ארבע|חמש|שש|שבע|שמונה|תשע", re.I)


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
- Use hand_over if the caller asks for a person, the ID stays wrong, or you have no answer. A no is an answer too.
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
        self.over = False
        self.language = "en"
        self.heard = ""                 # everything the caller said
        self.read: set = set()          # the skills whose rules the model has seen on this call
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
        self.chat.say(f"{text}\n{IN_HEBREW}" if before == "en" and self.language == "he" else text)
        said: list[str] = []
        retried = held_back = False
        started = self.trace.elapsed
        for _ in range(self.settings.max_steps):
            if self.trace.elapsed - started > self.settings.max_seconds:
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
            if not reply.tool_calls and self._knows_no_rules() and not held_back:
                held_back = True        # the caller hears nothing yet
                self.trace.log("held_back", text=reply.text)
                self.chat.say(NOT_READ)
                continue
            if reply.text and reply.text not in said:       # a small model may say it again after a tool
                said.append(reply.text)
                self.trace.log("rookie", text=reply.text)
            if not reply.tool_calls:
                return " ".join(said)
            was_verified = self.account.verified
            self.chat.add_results([self._run(call) for call in reply.tool_calls])
            self.read |= {call.args.get("name") for call in reply.tool_calls if call.name == "open_skill"}
            if self._knows_no_rules() and not was_verified:      # it has just seen the bills
                self.trace.log("reminded")
                self.chat.say(READ_FIRST)
        return self._give_up("step limit", said)

    def wrap_up(self) -> None:
        """The caller has hung up. People often do that without a goodbye, so ask for the reason
        if it is missing. If a colleague took the call over, that person logs it."""
        missing = self.heard and not (self.over or self.account.reason or self.account.handed_over)
        self.over = True
        if not missing:
            return
        self.trace.log("hung_up")
        self.chat.say(HUNG_UP)
        for _ in range(2):              # twice, because the first reason may not be on the list
            try:
                reply = self.chat.step()
            except ModelError as error:
                self.trace.log("error", error=str(error))
                return
            self.trace.model_call(reply)
            if reply.stop != "tools":
                return
            self.chat.add_results([self._run(call) if call.name == "log_call_reason" else self._result(
                call, {"error": "The caller has hung up. Only log the reason."}) for call in reply.tool_calls])
            if self.account.reason:
                return

    def _knows_no_rules(self) -> bool:
        """The caller is verified, so Rookie may talk about the account now, but it has read no
        skill yet, or only how to check an ID."""
        return self.account.verified and not self.read - {"identity"}

    def _run(self, call) -> ToolResult:
        self.trace.log("tool", name=call.name, args=call.args)
        if call.name == "open_skill":
            skill = self.skills.get(call.args.get("name"))
            if skill is None:
                return self._result(call, {"error": "No such skill."})
            self.trace.log("skill", name=skill.name,
                           rules=[{"text": r.text, "source": r.source} for r in skill.rules])
            rules = "\n".join(r.line() for r in skill.rules)
            if self.account.verified:       # a small model compares what stands side by side
                rules += f"\n{CHECK}{self.account.in_short()}."
            names = self._in_hebrew(rules)
            return ToolResult(call.id, f"{rules}\nIn Hebrew, say: {names}" if names else rules)
        if call.name == "verify_identity" and not self._was_said(str(call.args.get("id_last4"))):
            return self._result(call, {"error": "The caller has not said these digits. Ask for them."})
        # Identity comes first, then the rules, then permission: nobody is asked to approve a
        # locked account, or an action whose rules were never read.
        if self.account.verified or call.name not in NEEDS_ID:
            skill = self.gate.policy.actions.get(call.name)
            if skill in self.skills and skill not in self.read:
                return self._result(call, {"error": f"Read the skill {skill} first, then decide again."})
            decision = self.gate.check(call.name, call.args)
            if decision.skill:
                self.trace.log("gate", action=call.name, skill=decision.skill,
                               level=decision.level, allowed=decision.allowed)
            if not decision.allowed:
                return self._result(call, {"blocked": decision.message})
        return self._result(call, self.account.run(call.name, call.args))

    def _was_said(self, digits: str) -> bool:
        """A model may invent digits. Number words count too, because speech can arrive as words."""
        return (digits in re.sub(r"\D", "", self.heard)
                or len(NUMBER_WORD.findall(self.heard)) >= len(digits))

    def _result(self, call, result: dict) -> ToolResult:
        self.trace.log("result", name=call.name, result=result)
        failed = "error" in result or "blocked" in result
        names = self._in_hebrew(json.dumps(result))
        if names:
            result = {**result, "in_hebrew_say": names}
        return ToolResult(call.id, json.dumps(result, ensure_ascii=False), failed)

    def _in_hebrew(self, text: str) -> str:
        """On a call in Hebrew: the company's own names for what is in the text."""
        if self.language != "he":
            return ""
        return "; ".join(f"{name} = {hebrew}" for name, hebrew in HEBREW_NAMES.items() if name in text.lower())

    def _give_up(self, why: str, said: list) -> str:
        self.account.run("hand_over", {"why": why})
        self.over = True
        self.trace.log("handover", why=why)
        self.trace.log("rookie", text=HANDOVER[self.language])
        return " ".join(said + [HANDOVER[self.language]])
