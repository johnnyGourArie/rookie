"""Is everything in place? Asks each service for one small thing, so that a missing key
or permission shows up here and not in the middle of a long run.
"""
from __future__ import annotations

import sys

from . import config, console, fix, models, pulls, voice
from .loop import open_skill_tool

READY = {"type": "object", "properties": {"ready": {"type": "boolean"}}, "required": ["ready"],
         "additionalProperties": False}
WORD = "שלום"


def calls(settings) -> str:
    if settings.provider == "standin":
        return "the scripted stand-in needs no key"
    if sys.version_info < (3, 10):
        raise SystemExit(f"Python {sys.version_info[0]}.{sys.version_info[1]} is too old for the AI packages. "
                         "Get a newer one: https://www.python.org/downloads/")
    model = models.load(settings)
    model.structured("This is a test.", "Are you ready?", READY, effort="low")
    chat = model.chat("This is a test. Do what the user asks.", [open_skill_tool(["billing"])])
    chat.say("Read the skill called billing.")
    if not chat.step().tool_calls:
        raise models.ModelError(f"{settings.model} answered, but it did not use the tool it was given. "
                                "Rookie needs a model that can call tools.")
    customer = models.load(settings, settings.customer_model, effort="low").chat("This is a test.", [])
    customer.say("Are you ready?")
    customer.step()
    if settings.model == settings.customer_model:
        return f"{settings.model} answered"
    return f"{settings.model} and {settings.customer_model} both answered"


def pull_requests(settings) -> str:
    pulls.check_ready(config.ROOT, pr=True)
    return "a fix can go to GitHub"


def talking(settings) -> str:
    sound, kind = voice.speak(WORD)
    heard = voice.transcribe(sound, kind, "he")
    return f"{voice.voices()[0]} said {WORD}, {voice.ears()[0]} heard {heard}"


def run(settings) -> bool:
    """One line for each part, and what to do about the ones that are not ready."""
    found = {}
    for name, part in (("Calls", calls), ("Pull requests", pull_requests), ("Talking", talking)):
        try:
            told, found[name] = part(settings), True
        except (models.ModelError, fix.FixError, voice.VoiceError, SystemExit) as error:
            told, found[name] = str(error), False
        mark = console.green("ready  ") if found[name] else console.yellow("not yet")
        print(f"  {name:14} {mark}  " + told.replace("\n", "\n" + " " * 26))
    print(console.dim("  Only calls are needed. The others are for `fix --pr`, and for a better voice than your browser's own."))
    return found["Calls"]
