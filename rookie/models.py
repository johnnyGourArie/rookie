"""One interface to two AI providers, so the model can be swapped in settings.

    model = load(settings)
    chat = model.chat(system, tools)       # a conversation that can use tools
    chat.say("Why did my bill go up?")
    reply = chat.step()                    # text and/or tool calls
    chat.add_results([...])                # then step() again
    data, reply = model.structured(system, prompt, schema)     # JSON, no tools

Tools are plain dicts: {"name", "description", "input_schema"}.
`SavedModel` records real answers and replays them later with no key.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import ROOT
from .trace import BUDGET

RETRIES = 8         # a new account's rate limit is low, and test calls run side by side
TOO_FAST = ("This account may not send so many requests at once. Put ROOKIE_WORKERS=2 in .env, "
            "wait a minute and try again.")
SAVED_ANSWERS = ROOT / "tests" / "saved_answers.jsonl"


class ModelError(Exception):
    """The model could not be reached, or gave nothing usable."""


class BrokenOff(ModelError):
    """A streamed answer stopped halfway. The SDK retries everything except this."""


def check_budget() -> None:
    if BUDGET.used_up:
        raise ModelError(f"Stopped: this run has cost ${BUDGET.spent:.2f} and its limit is "
                         f"${BUDGET.limit:.2f}. To allow more, set ROOKIE_MAX_RUN_COST in .env.")


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class ToolResult:
    id: str
    content: str
    is_error: bool = False


@dataclass
class Usage:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0


@dataclass
class Reply:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    stop: str = "done"      # done | tools | refused | cut_off | bad_schema
    model: str = ""
    usage: Usage = field(default_factory=Usage)
    seconds: float = 0.0


# ---------------------------------------------------------------- Anthropic

class AnthropicModel:
    def __init__(self, model: str, effort: str = "medium"):
        try:
            import anthropic
        except ImportError:
            raise SystemExit("Install the SDK first:  pip install -r requirements.txt")
        self.sdk = anthropic
        self.client = anthropic.Anthropic(max_retries=RETRIES)
        self.model = model
        self.effort = effort

    def _safety(self) -> dict:
        # If the model declines for policy reasons, the API retries on a fallback model.
        if "haiku" in self.model:
            return {}
        return {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

    def _call(self, request):
        sdk = self.sdk
        check_budget()
        try:
            return request()
        except sdk.AuthenticationError:
            raise ModelError("The API key was rejected. Check ANTHROPIC_API_KEY.")
        except sdk.RateLimitError as error:
            spent = error.error_code == "enforced_spend_limit_reached"
            raise ModelError("This account has reached its spending limit for the month. Raise it in the "
                             "Claude Console." if spent else f"{TOO_FAST} ({error.message})")
        except sdk.APIStatusError as error:
            raise ModelError(f"API error {error.status_code}: {error.message}")
        except sdk.APIConnectionError as error:
            raise ModelError(f"Could not reach the API: {error}")
        except TypeError as error:
            if "authentication" not in str(error):
                raise
            raise ModelError("No credentials. Run `ant auth login`, or put ANTHROPIC_API_KEY in "
                             ".env. To try Rookie without a key: python -m rookie replay")

    def chat(self, system: str, tools: list):
        return _AnthropicChat(self, system, tools)

    def structured(self, system: str, prompt: str, schema: dict, effort: str = "high"):
        for tries_left in (2, 1, 0):
            started = time.monotonic()

            def request():
                # Thinking counts as well, and an answer that is cut off is paid for and lost.
                with self.client.beta.messages.stream(
                        model=self.model, max_tokens=64000, system=system,
                        messages=[{"role": "user", "content": prompt}],
                        thinking={"type": "adaptive"},
                        output_config={"effort": effort,
                                       "format": {"type": "json_schema", "schema": schema}},
                        **self._safety()) as stream:
                    try:
                        return stream.get_final_message()
                    except self.sdk.APIError as error:
                        raise BrokenOff(f"The answer broke off: {error}")

            try:
                response = self._call(request)
            except BrokenOff:
                if not tries_left:
                    raise
                continue
            reply, _ = _read_anthropic(response)
            reply.seconds = time.monotonic() - started
            if reply.stop == "done":
                last = [b.text for b in response.content if b.type == "text"][-1]
                return json.loads(last), reply
            if reply.stop != "bad_schema":
                break
        raise ModelError(f"No usable answer from the model ({reply.stop}).")


class _AnthropicChat:
    def __init__(self, owner: AnthropicModel, system: str, tools: list):
        self.owner = owner
        self.system = system
        self.tools = [dict(tool, strict=True) for tool in tools]
        self.messages: list = []        # append-only, as thinking blocks require

    def say(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def add_results(self, results: list) -> None:
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": r.id, "content": r.content,
             "is_error": r.is_error} for r in results]})

    def step(self) -> Reply:
        owner = self.owner
        started = time.monotonic()
        extra = {"tools": self.tools} if self.tools else {}
        response = owner._call(lambda: owner.client.beta.messages.create(
            model=owner.model, max_tokens=16000, system=self.system, **extra,
            messages=self.messages, thinking={"type": "adaptive"},
            output_config={"effort": owner.effort}, cache_control={"type": "ephemeral"},
            **owner._safety()))
        reply, keep = _read_anthropic(response)
        reply.seconds = time.monotonic() - started
        if keep is not None:
            self.messages.append({"role": "assistant", "content": keep})
        return reply


def _read_anthropic(response):
    stop = {"end_turn": "done", "stop_sequence": "done", "tool_use": "tools",
            "refusal": "refused", "schema_enforcement_failed": "bad_schema",
            }.get(response.stop_reason, "cut_off")
    content = list(response.content)
    # After a mid-reply fallback, earlier thinking and tool blocks must not be replayed or run.
    switch = max((i for i, b in enumerate(content) if b.type == "fallback"), default=0)
    content = [b for i, b in enumerate(content) if i >= switch or b.type in ("text", "fallback")]
    usage = response.usage
    reply = Reply(
        text="".join(b.text for b in content if b.type == "text").strip(),
        tool_calls=[ToolCall(b.id, b.name, b.input) for b in content if b.type == "tool_use"]
        if stop == "tools" else [],
        stop=stop, model=response.model,
        usage=Usage(usage.input_tokens, usage.output_tokens,
                    usage.cache_read_input_tokens or 0, usage.cache_creation_input_tokens or 0))
    BUDGET.add(reply)
    return reply, content if stop in ("done", "tools") else None


# ---------------------------------------------------------------- OpenAI

class OpenAIModel:
    def __init__(self, model: str, effort: str = "medium"):
        try:
            import openai
        except ImportError:
            raise SystemExit("Install the SDK first:  pip install openai")
        self.sdk = openai
        try:
            self.client = openai.OpenAI(max_retries=RETRIES)
        except openai.OpenAIError as error:
            raise SystemExit(f"OpenAI is not set up: {error}")
        self.model = model
        self.effort = effort

    def _call(self, request):
        check_budget()
        try:
            return request()
        except self.sdk.OpenAIError as error:
            limited = isinstance(error, self.sdk.RateLimitError) and error.code != "insufficient_quota"
            raise ModelError(f"{TOO_FAST} ({error})" if limited else f"OpenAI error: {error}")

    def chat(self, system: str, tools: list):
        return _OpenAIChat(self, system, tools)

    def structured(self, system: str, prompt: str, schema: dict, effort: str = "high"):
        started = time.monotonic()
        response = self._call(lambda: self.client.responses.create(
            model=self.model, instructions=system, input=prompt, reasoning={"effort": effort},
            text={"format": {"type": "json_schema", "name": "answer", "schema": schema,
                             "strict": True}}))
        reply = _read_openai(response)
        reply.seconds = time.monotonic() - started
        if reply.stop != "done":
            raise ModelError(f"No usable answer from the model ({reply.stop}).")
        return json.loads(response.output_text), reply


class _OpenAIChat:
    def __init__(self, owner: OpenAIModel, system: str, tools: list):
        self.owner = owner
        self.system = system
        self.tools = [{"type": "function", "name": t["name"], "description": t["description"],
                       "parameters": t["input_schema"], "strict": True} for t in tools]
        self.pending: list = []         # not yet sent; OpenAI keeps the rest
        self.previous: str | None = None

    def say(self, text: str) -> None:
        self.pending.append({"role": "user", "content": text})

    def add_results(self, results: list) -> None:
        self.pending += [{"type": "function_call_output", "call_id": r.id, "output": r.content}
                         for r in results]

    def step(self) -> Reply:
        owner = self.owner
        started = time.monotonic()
        extra = {"previous_response_id": self.previous} if self.previous else {}
        response = owner._call(lambda: owner.client.responses.create(
            model=owner.model, instructions=self.system, input=self.pending, tools=self.tools,
            reasoning={"effort": owner.effort}, **extra))
        reply = _read_openai(response)
        reply.seconds = time.monotonic() - started
        if reply.stop in ("done", "tools"):
            self.previous, self.pending = response.id, []
        return reply


def _read_openai(response) -> Reply:
    calls = [item for item in response.output if item.type == "function_call"]
    refused = any(part.type == "refusal" for item in response.output if item.type == "message"
                  for part in item.content)
    if response.status == "incomplete":
        details = response.incomplete_details
        stop = "refused" if details and details.reason == "content_filter" else "cut_off"
    elif refused:
        stop = "refused"
    elif response.status != "completed":
        stop = "cut_off"
    else:
        stop = "tools" if calls else "done"
    tool_calls = []
    if stop == "tools":
        try:
            tool_calls = [ToolCall(c.call_id, c.name, json.loads(c.arguments or "{}")) for c in calls]
        except json.JSONDecodeError:
            stop = "bad_schema"
    usage, details = response.usage, response.usage.input_tokens_details
    cached = details.cached_tokens if details else 0
    written = getattr(details, "cache_write_tokens", 0) or 0      # both are part of input_tokens
    reply = Reply(text=response.output_text.strip(), tool_calls=tool_calls, stop=stop,
                  model=response.model,
                  usage=Usage(usage.input_tokens - cached - written, usage.output_tokens,
                              cached, written))
    BUDGET.add(reply)
    return reply


# ---------------------------------------------------------------- saved answers

class SavedModel:
    """Records a model's answers, or replays them with no key (what CI does)."""

    _lock = threading.Lock()            # shared: two recorders may write the same file

    def __init__(self, path: Path, inner=None):
        self.path = Path(path)
        self.inner = inner              # None means replay
        self.model = inner.model if inner else "saved answers"
        self._answers: dict = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if "key" in row:
                    self._answers[row["key"]] = row["value"]

    @staticmethod
    def key(request) -> str:
        text = json.dumps(request, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()[:24]

    def lookup(self, key: str) -> dict:
        if key not in self._answers:
            raise ModelError("No saved answer for this request. Record again: "
                             "python -m rookie drill --answers record")
        return self._answers[key]

    def store(self, key: str, value: dict) -> None:
        with self._lock:
            self._answers[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")

    def chat(self, system: str, tools: list):
        return _SavedChat(self, system, tools)

    def structured(self, system: str, prompt: str, schema: dict, effort: str = "high"):
        key = self.key(["structured", system, prompt, schema])
        if self.inner is None:
            saved = self.lookup(key)
            return saved["data"], Reply(model=saved["model"])
        data, reply = self.inner.structured(system, prompt, schema, effort)
        self.store(key, {"data": data, "model": reply.model})
        return data, reply


class _SavedChat:
    def __init__(self, owner: SavedModel, system: str, tools: list):
        self.owner = owner
        self.history = [system, [t["name"] for t in tools]]
        self.inner = owner.inner.chat(system, tools) if owner.inner else None

    def say(self, text: str) -> None:
        self.history.append(["say", text])
        if self.inner:
            self.inner.say(text)

    def add_results(self, results: list) -> None:
        self.history.append(["results", [r.content for r in results]])
        if self.inner:
            self.inner.add_results(results)

    def step(self) -> Reply:
        key = self.owner.key(self.history)
        if self.inner:
            reply = self.inner.step()
            self.owner.store(key, asdict(reply))
        else:
            saved = dict(self.owner.lookup(key))
            saved["tool_calls"] = [ToolCall(**c) for c in saved["tool_calls"]]
            saved["usage"] = Usage(**saved["usage"])
            reply = Reply(**saved)
        self.history.append(["reply", reply.text, [[c.name, c.args] for c in reply.tool_calls]])
        return reply


def start_recording(settings, path: Path = SAVED_ANSWERS) -> None:
    """Begin a fresh set of saved answers, noting which model gave them."""
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {"meta": {"provider": settings.provider, "model": settings.model}}
    path.write_text(json.dumps(meta) + "\n", encoding="utf-8")


def saved_meta(path: Path = SAVED_ANSWERS) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8").splitlines()[0]).get("meta")


def load(settings, model: str | None = None, answers: str | None = None,
         effort: str | None = None):
    """The model named in the settings. answers: None, "record" or "replay"."""
    if answers == "replay":
        saved = SavedModel(SAVED_ANSWERS)
        saved.model = model or settings.model
        return saved
    BUDGET.limit = settings.max_run_cost
    name = model or settings.model
    effort = effort or settings.effort
    if settings.provider == "standin":
        from .standin import StandInModel
        inner = StandInModel()
    elif settings.provider == "openai":
        inner = OpenAIModel(name, effort)
    else:
        inner = AnthropicModel(name, effort)
    return SavedModel(SAVED_ANSWERS, inner) if answers == "record" else inner
