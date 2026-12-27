"""Is everything in place? Asks each service for one small thing, so that a missing key
or permission shows up here and not in the middle of a long run.
"""
from __future__ import annotations

from . import config, console, fix, home_voice, models, pulls, terminal, voice
from .config import COMMAND
from .loop import open_skill_tool

READY = {"type": "object", "properties": {"ready": {"type": "boolean"}}, "required": ["ready"],
         "additionalProperties": False}
WORDS = {"he": "שלום", "en": "Hello"}


class NotNeeded(config.Trouble):
    """Fine without. It says what would make it better."""


def watching(settings) -> str:
    return f"A recorded first day needs nothing:  {COMMAND} tour"


def thinking(settings) -> str:
    if settings.provider == "standin":
        return "The stand-in, a script, needs no key. It measures nothing."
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
        return f"{settings.model} answered."
    return f"{settings.model} and {settings.customer_model} both answered."


def talking(settings) -> str:
    language = next((language for language, word in WORDS.items() if voice.voices(word)), None)
    if not language:
        free = f" For a natural voice, free:  {COMMAND} voice" if home_voice.fits() else ""
        raise NotNeeded(f"Your browser speaks and listens.{free}")
    word = WORDS[language]
    mouth, ears = voice.NAMES[voice.voices(word)[0]], voice.ears()
    sound, kind = voice.speak(word)
    if not ears:
        return f"{mouth} speaks, and your browser listens."
    return f"{mouth} said “{word}”, and {voice.NAMES[ears[0]]} heard “{voice.transcribe(sound, kind, language)}”."


def repairing(settings) -> str:
    try:
        pulls.check_ready(config.ROOT)
    except fix.FixError as error:
        raise NotNeeded(f"Not here yet. {error}") from error
    try:
        pulls.check_ready(config.ROOT, pr=True)
    except fix.FixError as error:
        return f"A repair becomes a branch in git. {error}"
    return "A repair becomes a branch in git, or a pull request on GitHub."


def run(settings) -> bool:
    """One line for each part. Only the model is needed for a call of your own."""
    console.title("What is ready")
    console.out()
    missing = None
    for name, part in (("Watch", watching), ("Think", thinking), ("Talk", talking), ("Repair", repairing)):
        with console.busy(""):
            try:
                mark, told = console.green("✓"), part(settings)
            except (NotNeeded, voice.VoiceError) as error:
                mark, told = console.yellow("–"), str(error)
            except models.ModelError as error:
                mark, told, missing = console.red("✗"), str(error), error
        console.out(console.message(told, 13, f"  {mark} {console.bold(f'{name:<9}')}"))
    if isinstance(missing, models.NoModel):
        terminal.ways_to_think()
    elif not missing:
        console.out(f"\n  Everything you need is there. Next:  {console.bold(COMMAND + ' train')}\n")
    return not missing
