import json

from rookie import config
from rookie.models import Reply, ToolCall


def customer(phone="050-000-0001"):
    records = json.loads((config.WORLD_DIR / "customers.json").read_text(encoding="utf-8"))
    return next(r for r in records if r["phone"] == phone)


class Script:
    """A model that does exactly what the test says, whatever Rookie's code answers."""

    model = "stand-in"

    def __init__(self, *replies, forever=None):
        self.replies, self.forever = list(replies), forever
        self.results = []

    def chat(self, system, tools):
        return self

    def say(self, text):
        pass

    def add_results(self, results):
        self.results += results

    def step(self):
        return self.replies.pop(0) if self.replies else self.forever or Reply("Done.", model="stand-in")


def use(*calls):
    return Reply(tool_calls=[ToolCall(f"c{i}", name, args) for i, (name, args) in enumerate(calls)],
                 stop="tools", model="stand-in")
