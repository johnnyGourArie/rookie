"""Records every step of a call with its time and cost."""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path

# USD per million tokens: (input, output, cache read). A cache write costs 1.25x input.
# Check the provider's pricing page before quoting a number from here.
PRICES = {
    "claude-opus-5-6": (4.00, 20.00, 0.20),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-opus-4-8": (5.00, 25.00, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "gpt-6.3-astra": (8.00, 40.00, 0.40),
    "gpt-6.2-sol": (2.00, 10.00, 0.10),
    "gpt-6-luna": (0.10, 0.50, 0.01),
    "stand-in": (0.0, 0.0, 0.0),
}


def cost_of(model: str, usage) -> float | None:
    """None means we have no price for this model, so no cost is claimed."""
    if model.startswith("local/"):      # it runs on your own computer
        return 0.0
    model = re.sub(r"-\d{4}-?\d\d-?\d\d$", "", model)      # a service may add the date of the version
    if model not in PRICES:
        return None
    inp, out, read = PRICES[model]
    total = (usage.input * inp + usage.output * out
             + usage.cache_read * read + usage.cache_write * inp * 1.25)
    return total / 1_000_000


class Budget:
    """What this run has cost so far, everything included, and where it stops.

    Rookie, the fake customers, the study and the repairs all spend from it.
    """

    def __init__(self):
        self.spent, self.limit = 0.0, float("inf")
        self._lock = threading.Lock()

    @property
    def used_up(self) -> bool:
        return self.spent >= self.limit

    def add(self, reply) -> None:
        cost = cost_of(reply.model, reply.usage)
        if cost is None:                 # no price known: count it as the dearest model we know
            cost = max(cost_of(name, reply.usage) for name in PRICES)
        with self._lock:
            self.spent += cost


BUDGET = Budget()


class Trace:
    def __init__(self, path: Path | None = None, listener=None, call_id: str | None = None):
        self.id = call_id or time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        self.path = Path(path) if path else None
        self.listeners = [listener] if listener else []
        self.events: list[dict] = []
        self.cost = 0.0
        self.cost_known = True
        self._start = time.monotonic()
        self._lock = threading.Lock()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._start

    def log(self, kind: str, **data) -> dict:
        with self._lock:
            event = {"t": round(self.elapsed, 2), "kind": kind, **data}
            self.events.append(event)
            if self.path:
                with self.path.open("a", encoding="utf-8", errors="replace") as f:
                    f.write(json.dumps(event, ensure_ascii=False) + "\n")
        for listener in self.listeners:
            listener(event)
        return event

    def model_call(self, reply) -> None:
        cost = cost_of(reply.model, reply.usage)
        if cost is None:
            self.cost_known = False
        else:
            self.cost += cost
        self.log("model", model=reply.model, seconds=round(reply.seconds, 2),
                 input_tokens=reply.usage.input, output_tokens=reply.usage.output,
                 cache_read_tokens=reply.usage.cache_read,
                 cost_usd=None if cost is None else round(cost, 5))


def read(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
