"""The agent loop: ask the model, run the tool it picks, repeat.

It stops at a step, time or cost limit, and then hands the call to a person.
"""
from __future__ import annotations

import json
import re

from . import skills as skill_files
from .config import HEBREW, TODAY
from .models import ModelError, ToolResult
from .tools import NEEDS_ID, TOOLS

# The program says these two itself, without the model, so they need both languages.
GREETING = {"en": "Hoopoe Telecom, Rookie speaking. How can I help?",
            "he": "שלום, כאן רוקי מ-Hoopoe Telecom. איך אפשר לעזור?"}
HANDOVER = {"en": "I'm passing you to a colleague who can help with this.",
            "he": "השיחה עוברת עכשיו לנציג שיוכל לעזור לך."}


def system_prompt(phone: str, skills: dict) -> str:
    listing = "\n".join(f"- {s.name}: {s.description}" for s in skills.values())
    return f"""You are Rookie, an AI customer service agent in your first week at Hoopoe Telecom, a mobile company.
You are on a phone call with the customer whose number is {phone}. Today is {TODAY}. You have already greeted them.

- Reply in the language the caller speaks. This is a phone call: one to three short sentences, no lists or markdown.
- Before you answer or act on a topic, read its skill with open_skill and follow it. Your skills are what you know about how this company works. If two rules disagree, a trainer's rule beats the handbook.
- Account tools work only after verify_identity succeeds.
- Say something is done only when the tool result says so. If an action is blocked, tell the caller what happens instead.
- Use hand_over if the caller asks for a person, or you cannot help.
- Log the call reason with log_call_reason before you say goodbye.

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
        self.chat = model.chat(system_prompt(account.record["phone"], self.skills), tools)
        self.over = False
        self.language = "en"
        trace.log("call_start", call=trace.id, phone=account.record["phone"], model=model.model)

    def hear(self, text: str) -> str:
        """One turn: the caller says something, Rookie works until it has a reply."""
        if self.over:
            return ""
        self.trace.log("caller", text=text)
        if re.search(r"[^\W\d]", text):          # words: digits alone say nothing about the language
            self.language = "he" if HEBREW.search(text) else "en"
        self.chat.say(text)
        said: list[str] = []
        retried = False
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
            if reply.text:
                said.append(reply.text)
                self.trace.log("rookie", text=reply.text)
            if not reply.tool_calls:
                return " ".join(said)
            self.chat.add_results([self._run(call) for call in reply.tool_calls])
        return self._give_up("step limit", said)

    def _run(self, call) -> ToolResult:
        self.trace.log("tool", name=call.name, args=call.args)
        if call.name == "open_skill":
            skill = self.skills.get(call.args.get("name"))
            if skill is None:
                return self._result(call, {"error": "No such skill."})
            self.trace.log("skill", name=skill.name,
                           rules=[{"text": r.text, "source": r.source} for r in skill.rules])
            return ToolResult(call.id, "\n".join(r.line() for r in skill.rules))
        # Identity comes before permission: nobody is asked to approve a locked account.
        if self.account.verified or call.name not in NEEDS_ID:
            decision = self.gate.check(call.name, call.args)
            if decision.skill:
                self.trace.log("gate", action=call.name, skill=decision.skill,
                               level=decision.level, allowed=decision.allowed)
            if not decision.allowed:
                return self._result(call, {"blocked": decision.message})
        return self._result(call, self.account.run(call.name, call.args))

    def _result(self, call, result: dict) -> ToolResult:
        self.trace.log("result", name=call.name, result=result)
        failed = "error" in result or "blocked" in result
        return ToolResult(call.id, json.dumps(result, ensure_ascii=False), failed)

    def _give_up(self, why: str, said: list) -> str:
        self.account.run("hand_over", {"why": why})
        self.over = True
        self.trace.log("handover", why=why)
        self.trace.log("rookie", text=HANDOVER[self.language])
        return " ".join(said + [HANDOVER[self.language]])
