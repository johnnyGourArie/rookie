"""Settings, read from the environment and an optional .env file, and the files that Rookie keeps."""
from __future__ import annotations

import codecs
import json
import math
import os
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOTENV = ROOT / ".env"                  # keys and settings
SKILLS_DIR = ROOT / "skills"            # what Rookie knows now
WORLD_DIR = ROOT / "world"              # the practice company
DAY_ONE_DIR = WORLD_DIR / "day_one"     # what Rookie knows from the handbook alone

PYTHON = "python" if os.name == "nt" else "python3"
COMMAND = f"{PYTHON} -m rookie"         # what to type, in everything that says so
TODAY = "2026-12-22"                    # fixed, so tests and saved answers repeat
HEBREW = re.compile("[\u0590-\u05ff]")   # finds any Hebrew letter

DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-6",
    "openai": "gpt-6.3-astra",
    "local": "qwen3.5:9b",
    "standin": "stand-in",
}
DEFAULT_CUSTOMER_MODELS = {             # plays the caller in drills; a small model is enough
    "anthropic": "claude-haiku-5-5",
    "openai": "gpt-6-luna",
    "local": "qwen3.5:9b",              # a home computer has room for one model
    "standin": "stand-in",
}


class Trouble(Exception):
    """Something a person has to know or do. It is shown as it is, never as a traceback.
    After two spaces comes a command to type."""


def state_dir() -> Path:
    """Runtime files (git-ignored). ROOKIE_STATE moves them, which the tests use."""
    path = Path(os.environ.get("ROOKIE_STATE") or ROOT / "state")
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise Trouble(f"Rookie keeps its files in {path}, and that did not work: {error.strerror}. "
                      "ROOKIE_STATE can name another folder.") from error
    return path


def read_json(path: Path, kind: type):
    """What such a file holds, a dict or a list. None if there is no file yet."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError:                  # half a file, or no text at all
        data = None
    if not isinstance(data, kind):
        raise Trouble(f"{path} is damaged and cannot be read. Delete it, and Rookie starts that part again.")
    return data


def write_json(path: Path, data, indent: int | None = 2) -> None:
    write_whole(path, json.dumps(data, indent=indent, ensure_ascii=False))


def write_whole(path: Path, text: str) -> None:
    """The new file takes the old one's place only when it is complete, so a crash never leaves half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f"{path.name}.{uuid.uuid4().hex}")
    try:
        new.write_text(text, encoding="utf-8")
        for tries_left in reversed(range(20)):
            try:
                return os.replace(new, path)
            except PermissionError:     # Windows, while something else reads the old one
                if not tries_left:
                    raise
                time.sleep(0.05)
    finally:
        new.unlink(missing_ok=True)


def load_dotenv(path: Path | None = None) -> None:
    path = path or DOTENV
    if not path.exists():
        return
    raw = path.read_bytes()             # Windows likes to write UTF-16, or three bytes in front of UTF-8
    wide = raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    try:
        text = raw.decode("utf-16" if wide else "utf-8-sig")
    except UnicodeDecodeError:
        raise Trouble(f"{path} is not a plain text file. Save it again as text, in UTF-8.") from None
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            value = value.split(" #")[0].strip().strip("\"'")
            if value:
                os.environ.setdefault(key.strip(), value)


def _number(name: str, otherwise: float, least: float = 0, whole: bool = False):
    """A number from the settings. A wrong one is said at once, and never taken for no limit at all."""
    text = os.environ.get(name)
    if not text:
        return otherwise
    try:
        number = int(text) if whole else float(text)
    except ValueError:
        number = math.nan
    if not least <= number < math.inf:
        raise Trouble(f"{name} is set to {text}. It has to be a {'whole number' if whole else 'number'} "
                      f"from {least:g} up, such as {otherwise:g}.")
    return number


@dataclass
class Settings:
    provider: str
    model: str
    customer_model: str
    effort: str              # how hard the model thinks on a call
    max_steps: int = 8       # model calls in one turn
    max_seconds: float = 120 # one turn: how long the caller may be kept waiting
    max_cost: float = 0.50   # USD, one call
    max_run_cost: float = 10 # USD, everything one command does
    workers: int = 8         # fake customers in parallel


def load(provider: str | None = None, model: str | None = None) -> Settings:
    load_dotenv()
    provider = provider or os.environ.get("ROOKIE_PROVIDER") or "anthropic"
    if provider not in DEFAULT_MODELS:
        raise Trouble(f"There is no provider called {provider}. These are: {', '.join(DEFAULT_MODELS)}.")
    env_prefix = f"ROOKIE_{provider.upper()}"
    chosen = model or os.environ.get(f"{env_prefix}_MODEL") or DEFAULT_MODELS[provider]
    customer = os.environ.get(f"{env_prefix}_CUSTOMER_MODEL") or DEFAULT_CUSTOMER_MODELS[provider]
    at_home = provider == "local"       # slower: one call at a time, and no thinking while a caller waits
    return Settings(
        provider=provider,
        model=chosen,
        customer_model=customer,
        effort=os.environ.get("ROOKIE_EFFORT") or ("low" if at_home else "medium"),
        max_seconds=600 if at_home else 120,
        max_cost=_number("ROOKIE_MAX_COST", 0.50),
        max_run_cost=_number("ROOKIE_MAX_RUN_COST", 10),
        workers=_number("ROOKIE_WORKERS", 1 if at_home else 8, least=1, whole=True),
    )
