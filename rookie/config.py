"""Settings, read from the environment and an optional .env file."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_dotenv(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            value = value.split(" #")[0].strip().strip("\"'")
            if value:
                os.environ.setdefault(key.strip(), value)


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
        max_cost=float(os.environ.get("ROOKIE_MAX_COST") or 0.50),
        max_run_cost=float(os.environ.get("ROOKIE_MAX_RUN_COST") or 10),
        workers=int(os.environ.get("ROOKIE_WORKERS") or (1 if at_home else 8)),
    )
