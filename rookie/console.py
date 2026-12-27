"""What Rookie looks like in a terminal. Who speaks stands on the left, and long lines stay in their column."""
from __future__ import annotations

import contextlib
import itertools
import os
import re
import shutil
import sys
import textwrap
import threading
import time

try:
    import readline                     # lets the arrow keys work while you type
except ImportError:                     # Windows brings its own
    readline = None
try:
    import termios
except ImportError:                     # Windows
    import msvcrt
    termios = None

from . import words
from .config import COMMAND

COLUMN = 11                             # where the words start, after "  Trainer  "
WATCHED = sys.stdout.isatty()           # somebody is looking, so things may move
COLORS = WATCHED and "NO_COLOR" not in os.environ
if COLORS and os.name == "nt":
    os.system("")                       # an older Windows console shows colors only after this


def paint(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if COLORS and text else text


def dim(text): return paint("2", text)
def bold(text): return paint("1", text)
def red(text): return paint("31", text)
def green(text): return paint("32", text)
def yellow(text): return paint("33", text)
def blue(text): return paint("94", text)
def badge(number): return paint("1;38;5;16;48;5;221", f" {number} ")


VOICES = {"Rookie": "1;94", "Trainer": "1;33"}
# Rookie's face, two rows of dots to a line, in colors that every terminal has.
FACE = [
    ".bbbbbbbbbbbb.",
    "bbbbnnnnnnbbbb",
    "bbbnwwwwwwnbbb",
    "bbnwwwwwwwwnbb",
    "bbywwwwwwwwybb",
    "bbywwkwwkwwybb",
    "bbywwkwwkwwybb",
    "bbywwwwwwwwybb",
    "bbbwwkwwkwwbbb",
    "bbbwwwkkwwwbbb",
    "bbbbwwwwwwbbbb",
    ".bbbbbbbbbbbb.",
]
DOTS = {"b": 27, "n": 17, "w": 231, "y": 221, "k": 233}


# ------------------------------------------------------------ writing

_screen = threading.RLock()             # the line that moves and everything else take turns
_moving = False                         # is the last line on the screen one that moves?
_ending = ""                            # the last two letters before it


def out(text: str = "", end: str = "\n") -> None:
    global _moving, _ending
    with _screen:
        print(("\r\033[K" if _moving else "") + text, end=end, flush=True)
        _moving, _ending = False, (_ending + text + end)[-2:]


def gap() -> None:
    """One empty line, unless there is one already."""
    if _ending != "\n\n":
        out()


def width() -> int:
    return min(shutil.get_terminal_size((92, 24)).columns, 92) - 1


def wrap(text: str, left: int) -> list[str]:
    return textwrap.wrap(text, max(24, width() - left), break_long_words=False, break_on_hyphens=False) or [""]


def paragraph(text: str, left: int = 2, color=str) -> None:
    for line in wrap(text, left):
        out(" " * left + color(line))


def message(text: str, left: int = 2, mark: str = "") -> str:
    """After two spaces comes a command to type, which is never broken into two lines."""
    lines, command = [], ""
    for part in text.split("\n"):
        words_, _, command = part.partition("  ")
        lines += wrap(words_, left)
        if command and len(lines[-1]) + 2 + len(command) <= width() - left:
            lines[-1] += "  " + bold(command)
        elif command:
            lines.append(bold(command))
    return (mark or " " * left) + ("\n" + " " * left).join(lines)


def title(text: str, small: str = "") -> None:
    gap()
    out("  " + bold(text))
    if small:
        paragraph(small, color=dim)


def entry(mark: str, text: str, small: str = "", left: int = COLUMN, color=str, small_color=dim) -> None:
    """A mark and a text beside it, then something small if there is any."""
    lines = wrap(text, left + 2)
    painted = [color(line) for line in lines]
    if small and len(lines[-1]) + 2 + len(small) <= width() - left - 2:
        painted[-1] += "  " + small_color(small)
    elif small:
        painted += [small_color(line) for line in wrap(small, left + 2)]
    for number, line in enumerate(painted):
        out(" " * left + (mark if number == 0 else " ") + " " + line)


def fact(name: str, text: str, color=str) -> None:
    """A name on the left, and what is true about it."""
    room = max(14, len(name) + 2)
    for number, line in enumerate(wrap(text, 2 + room)):
        out("  " + (dim(f"{name:<{room}}") if number == 0 else " " * room) + color(line))


def table(name: str, rows: list) -> None:
    """The first row holds the names of the columns, the first column the names of the rows."""
    title(name)
    wide = [max(len(row[place]) for row in rows) for place in range(len(rows[0]))]
    for number, row in enumerate(rows):
        line = f"{row[0]:<{wide[0]}}" + "".join(f"{cell:>{room + 4}}" for cell, room in zip(row[1:], wide[1:]))
        out("    " + (line if number else dim(line)))


def command(what: str, about: str = "", room: int = 28) -> None:
    """Something to type, and what it does."""
    line = f"{COMMAND} {what}".strip()
    out(f"    {bold(line)}{' ' * max(3, room + len(COMMAND) - len(line))}{about}".rstrip())


def say(who: str, text: str, slowly: bool = False) -> None:
    lines = wrap(text, COLUMN)
    out("  " + paint(VOICES.get(who, "1"), f"{who:<{COLUMN - 2}}"), end="")
    for number, line in enumerate(lines):
        if number:
            out(" " * COLUMN, end="")
        for word in line.split(" ") if slowly else [line]:
            out(word + (" " if slowly else ""), end="")
            time.sleep(0.045 if slowly else 0)
        out()


def _forget_what_was_typed() -> None:
    """A question has to be read before it is answered, so what was typed before it came can't be the answer."""
    if not sys.stdin.isatty():
        return
    if termios:
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    else:
        while msvcrt.kbhit():
            msvcrt.getwch()


def _typed(prompt: str, question: bool = True) -> str:
    global _ending
    out(end="")
    if question:
        _forget_what_was_typed()
    if readline and COLORS:             # it has to know which part of the line takes no room
        prompt = re.sub(r"(\033\[[\d;]*m)", "\001\\1\002", prompt)
    _ending = "?\n"                     # what is typed ends with Enter
    return input(prompt).strip()


def listen(who: str) -> str:
    """What somebody says, typed into their column. A caller may already type while Rookie is still talking."""
    return _typed("  " + paint(VOICES.get(who, "1"), f"{who:<{COLUMN - 2}}"), question=who == "Trainer")


def ask(question: str, default: str = "", left: int = 2, color=bold) -> str:
    """What the person types. Enter, or no more input, means the default."""
    lines = wrap(question, left)
    for line in lines[:-1]:
        out(" " * left + color(line))
    try:
        return _typed(f"{' ' * left}{color(lines[-1])} ") or default
    except (EOFError, KeyboardInterrupt):
        out()
        return default


def choose(question: str, options, last: str) -> list[int]:
    """Numbered options, one to a line. Returns the numbers that were typed, counted from zero."""
    title(question)
    options = list(options)
    for number, option in enumerate(options, 1):
        out(f"    {bold(str(number))}  {option}")
    picks = [int(pick) for pick in re.findall(r"\d+", ask(last))]
    return [pick - 1 for pick in picks if 1 <= pick <= len(options)]


def yes(question: str, default: bool = True, left: int = 2, color=bold) -> bool:
    """Only a yes is a yes. "You know what, leave it" begins with a y too."""
    answer = ask(f"{question} [{'Y/n' if default else 'y/N'}]", "y" if default else "n", left, color)
    return re.split(r"\W", answer.lower())[0] in ("y", "yes", "yep", "yeah", "ok", "okay", "sure", "כן")


def welcome(*beside: str) -> None:
    """Rookie's face, with a few lines beside it."""
    if not COLORS:
        for line in beside:
            out("  " + line)
        return
    for number, (top, bottom) in enumerate(zip(FACE[::2], FACE[1::2])):
        dots = ""
        for above, below in zip(top, bottom):
            upper, lower = DOTS.get(above), DOTS.get(below)
            dots += (" " if upper == lower is None else paint(f"38;5;{lower}", "▄") if upper is None else
                     paint(f"38;5;{upper}", "▀") if lower is None else paint(f"38;5;{upper};48;5;{lower}", "▀"))
        text = beside[number - 1] if 0 < number <= len(beside) else ""
        out(f"  {dots}   {text}".rstrip())


# ------------------------------------------------------------ waiting

def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02}"


class busy:
    """While something takes its time, the last line moves and counts the seconds:

        with busy("Reading the handbook") as line:
            line.text = "Reading the calls"
    """

    def __init__(self, text: str, left: int = 2):
        self.text, self.left = text, left
        self.over, self.began = threading.Event(), time.monotonic()

    def __enter__(self) -> busy:
        if WATCHED:
            self.thread = threading.Thread(target=self._move, daemon=True)
            self.thread.start()
        elif self.text:
            out(" " * self.left + self.text + "...")
        return self

    def __exit__(self, *_) -> None:
        self.over.set()
        if WATCHED:
            self.thread.join()
            if _moving:
                out(end="")

    def _move(self) -> None:
        global _moving
        for dots in itertools.cycle(("●··", "·●·", "··●", "·●·")):
            if self.over.wait(0.22):
                return
            with _screen:
                if not _asking:
                    line = " ".join((dots, self.text)).strip()[:width() - self.left - 8]
                    print(f"\r\033[K{' ' * self.left}{blue(line[:3])}{line[3:]}  "
                          f"{dim(clock(time.monotonic() - self.began))}", end="", flush=True)
                    _moving = True


_asking = 0


@contextlib.contextmanager
def still():
    """Nothing moves while a person types."""
    global _asking
    with _screen:
        _asking += 1
        out(end="")
    try:
        yield
    finally:
        with _screen:
            _asking -= 1


# ------------------------------------------------------------ a call

def from_where(source: str):
    """The color of a rule's source, the same as on the page: trainer, repair, calls or handbook."""
    if "trainer" in source:
        return yellow
    if source.startswith("mistake"):
        return green
    return blue if source.startswith("calls") else dim


_doing = ""


def doing() -> str:
    return _doing


def show(event: dict, caller: bool = True, detail: bool = True, slowly: bool = False) -> None:
    """One event of a call. `detail` shows what is behind the words too."""
    global _doing
    kind = event["kind"]
    if kind == "caller" and caller:
        gap()
        say("Caller", event["text"], slowly)
    elif kind == "rookie":
        say("Rookie", event["text"], slowly)
    elif kind == "handover":
        entry(red("!"), f"Passed to a person: {event['why']}", color=red)
    elif kind == "error":
        entry(red("✗"), event["error"], color=red)
    elif not detail:
        return
    elif kind == "wary":
        why = ("This is neither English nor Hebrew, so nobody can check what Rookie says"
               if event.get("why") == "language" else "The caller gives orders, or says that it was allowed")
        entry(yellow("!"), f"{why}. So Rookie asks its trainer now")
    elif kind == "reminded":
        entry(yellow("!"), "Told to read the rules before the caller hears an answer")
    elif kind == "held_back":
        entry(yellow("!"), f"An answer was held back: it was about to {event['why']}")
    elif kind == "cut":
        entry(yellow("!"), f"Left out of the answer: {event['left_out'].strip()}")
    elif kind == "hung_up":
        entry(yellow("!"), "The caller hung up. It still has to file what the call was about")
    elif kind == "skill":
        entry(blue("▸"), f"Reads the rules: {event['name'].replace('-', ' ')}")
        for rule in event["rules"]:
            entry("·", rule["text"], words.source(rule["source"]), COLUMN + 2, small_color=from_where(rule["source"]))
    elif kind == "tool" and event["name"] != "open_skill":
        _doing = words.does(event["name"], event["args"])
    elif kind == "gate" and event["level"] == "alone":
        entry(green("✓"), "Allowed to do this alone. It earned that")
    elif kind == "result":
        result, doing, _doing = event["result"], _doing or event["name"], ""
        wrong = result.get("error") or result.get("blocked") or (
            "Wrong. The account stays closed." if result.get("verified") is False else "")
        holder = result.get("account") or {}
        about = ""
        if {"name", "years_as_customer", "plan"} <= set(holder):
            years = holder["years_as_customer"]
            about = f"{holder['name']}, customer for {years} {'year' if years == 1 else 'years'}, {holder['plan']}"
        entry(red("✗") if wrong else green("✓"), doing, words.bills(wrong.split("\n")[0]) or about)     # no rules twice
    elif kind == "model" and (event["input_tokens"] or event["output_tokens"]):
        cost = "" if event.get("cost_usd") is None else f", ${event['cost_usd']:.4f}"
        tokens = event["input_tokens"] + event.get("cache_read_tokens", 0)
        out(" " * COLUMN + dim(f"{event['seconds']} s, {tokens:,} tokens in, {event['output_tokens']:,} out{cost}"))
