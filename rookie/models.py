"""One interface to Claude, OpenAI and open models at home, so the model can be swapped in settings.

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
import os
import re
import shutil
import sys
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import COMMAND, DEFAULT_MODELS, PYTHON, ROOT, Trouble
from .trace import BUDGET, read

RETRIES = 8         # a new account's rate limit is low, and test calls run side by side
ONE_ANSWER = 180    # seconds for one answer on a call. The packages would wait ten minutes, nine times over
TOO_FAST = ("This account may not send so many requests at once. Put ROOKIE_WORKERS=2 in .env, "
            "wait a minute and try again.")
SAVED_ANSWERS = ROOT / "tests" / "saved_answers.jsonl"
OLLAMA = "http://localhost:11434/v1"
ANT = "https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart"
ROOM = 16_384       # tokens a model at home has to read: the handbook and 60 calls are 7,000, and then it answers


class ModelError(Trouble):
    """The model could not be reached, or gave nothing usable."""


class NoModel(ModelError):
    """Nothing is set up to think with yet: a package, a key or a sign-in is missing."""


def ways() -> list[dict]:
    """What someone without a model can do. The terminal and the page show the same three ways."""
    return [
        {"title": "Just watch", "about": "Rookie's first day, recorded. That needs no model.",
         "commands": [f"{COMMAND} tour"], "after": "", "link": None},
        {"title": "With Claude", "about": "",
         "commands": [f"{PYTHON} -m pip install -r requirements.txt", "ant auth login"],
         "after": "Or put ANTHROPIC_API_KEY in a file called .env, in place of the last line.",
         "link": None if shutil.which("ant") else ["Get the ant command", ANT]},
        {"title": "With a free model on this computer", "about": "Through Ollama, without a key.",
         "commands": [f"{PYTHON} -m pip install openai", f"ollama pull {DEFAULT_MODELS['local']}"],
         "after": "Then put ROOKIE_PROVIDER=local in a file called .env.",
         "link": None if shutil.which("ollama") else ["Get Ollama", "https://ollama.com/download"]},
    ]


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


def _object(text: str) -> dict | None:
    """The answer as data. None if it is something else: a service can stop halfway, or answer in words."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _tool_calls(calls: list) -> tuple[list, str]:
    """What the model wants to run, from (id, name, arguments as text) each. One broken call spoils the whole answer."""
    found = [ToolCall(number, name, _object(args or "{}")) for number, name, args in calls]
    return ([], "bad_schema") if any(call.args is None for call in found) else (found, "tools")


# ---------------------------------------------------------------- Anthropic

def _without_limits(shape):
    """A small model can write the same entry for ever, so each list has a longest length. Claude
    refuses such a limit, and the big models don't need it."""
    if isinstance(shape, dict):
        return {key: _without_limits(value) for key, value in shape.items() if key != "maxItems"}
    return [_without_limits(part) for part in shape] if isinstance(shape, list) else shape


class AnthropicModel:
    def __init__(self, model: str, effort: str = "medium"):
        try:
            import anthropic
        except ImportError:
            raise NoModel("The package that talks to Claude is missing. "
                          f"Get it with:  {PYTHON} -m pip install -r requirements.txt") from None
        self.sdk = anthropic
        self.client = anthropic.Anthropic(max_retries=RETRIES)
        signed = {name.lower() for name, value in self.client.default_headers.items() if value}
        if not (self.client.credentials or signed & {"x-api-key", "authorization"}):
            raise NoModel("There is no sign-in and no key for Claude yet.")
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
            raise ModelError("The API key was rejected. Check ANTHROPIC_API_KEY.") from None
        except sdk.RateLimitError as error:
            spent = error.error_code == "enforced_spend_limit_reached"
            raise ModelError("This account has reached its spending limit for the month. Raise it in the "
                             "Claude Console." if spent else f"{TOO_FAST} ({error.message})") from error
        except sdk.APIStatusError as error:
            raise ModelError(f"API error {error.status_code}: {error.message}") from error
        except sdk.APIConnectionError as error:
            raise ModelError(f"Could not reach the API: {error}") from error
        except sdk.CredentialsError as error:
            raise ModelError(f"The sign-in for Claude does not work any more: {error}  ant auth login") from error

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
                                       "format": {"type": "json_schema", "schema": _without_limits(schema)}},
                        **self._safety()) as stream:
                    try:
                        return stream.get_final_message()
                    except self.sdk.APIError as error:
                        raise BrokenOff(f"The answer broke off: {error}") from error

            try:
                response = self._call(request)
            except BrokenOff:
                if not tries_left:
                    raise
                continue
            reply, _ = _read_anthropic(response)
            reply.seconds = time.monotonic() - started
            if reply.stop == "done":
                data = _object(([b.text for b in response.content if b.type == "text"] or [""])[-1])
                if data is not None:
                    return data, reply
                reply.stop = "bad_schema"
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
        # Two cache marks: one after the instructions, which every call shares, and a moving one below.
        system = [{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}]
        response = owner._call(lambda: owner.client.beta.messages.create(
            model=owner.model, max_tokens=16000, system=system, **extra,
            messages=self.messages, thinking={"type": "adaptive"},
            output_config={"effort": owner.effort}, cache_control={"type": "ephemeral"},
            timeout=owner.sdk.Timeout(ONE_ANSWER, connect=10), **owner._safety()))
        reply, keep = _read_anthropic(response)
        reply.seconds = time.monotonic() - started
        if keep:                        # an empty message in the conversation would be refused from then on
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
            raise NoModel("The package that talks to this model is missing. "
                          f"Get it with:  {PYTHON} -m pip install openai") from None
        self.sdk = openai
        try:
            self.client = self._connect()
        except openai.OpenAIError:
            raise NoModel("There is no key for OpenAI yet. Put OPENAI_API_KEY in a file called .env.") from None
        self.model = model
        self.effort = effort

    def _connect(self):
        return self.sdk.OpenAI(max_retries=RETRIES)

    def _call(self, request):
        check_budget()
        try:
            return request()
        except self.sdk.OpenAIError as error:
            limited = isinstance(error, self.sdk.RateLimitError) and error.code != "insufficient_quota"
            raise ModelError(f"{TOO_FAST} ({error})" if limited else f"OpenAI error: {error}") from error

    def chat(self, system: str, tools: list):
        return _OpenAIChat(self, system, tools)

    def structured(self, system: str, prompt: str, schema: dict, effort: str = "high"):
        started = time.monotonic()
        response = self._call(lambda: self.client.responses.create(
            model=self.model, instructions=system, input=prompt, reasoning={"effort": effort},
            text={"format": {"type": "json_schema", "name": "answer", "schema": _without_limits(schema),
                             "strict": True}}))
        reply = _read_openai(response)
        reply.seconds = time.monotonic() - started
        data = _object(response.output_text) if reply.stop == "done" else None
        if data is None:
            raise ModelError(f"No usable answer from the model ({reply.stop}).")
        return data, reply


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
            reasoning={"effort": owner.effort}, timeout=owner.sdk.Timeout(ONE_ANSWER, connect=10), **extra))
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
        tool_calls, stop = _tool_calls([(c.call_id, c.name, c.arguments) for c in calls])
    usage, details = response.usage, response.usage.input_tokens_details
    cached = details.cached_tokens if details else 0
    written = getattr(details, "cache_write_tokens", 0) or 0      # both are part of input_tokens
    reply = Reply(text=response.output_text.strip(), tool_calls=tool_calls, stop=stop,
                  model=response.model,
                  usage=Usage(usage.input_tokens - cached - written, usage.output_tokens,
                              cached, written))
    BUDGET.add(reply)
    return reply


# ---------------------------------------------------------------- an open model at home

class LocalModel(OpenAIModel):
    """A free model on your own computer, through Ollama, LM Studio or llama.cpp. No key, no cost.

    It answers without thinking first, even after the long read: thinking took three times as long.
    ROOKIE_EFFORT=medium switches it on for everything."""

    roomy: set = set()      # servers that can read enough, so each is asked once

    def _connect(self):
        self.url = os.environ.get("ROOKIE_LOCAL_URL") or OLLAMA
        return self.sdk.OpenAI(base_url=self.url, api_key="none", max_retries=0, timeout=3600)

    def _call(self, request):
        try:
            return request()
        except self.sdk.APITimeoutError:
            raise ModelError("The model on this computer took more than an hour for one answer.") from None
        except self.sdk.APIConnectionError:
            raise ModelError(f"No model answers at {self.url}. Start one first, for example with Ollama:  "
                             "OLLAMA_CONTEXT_LENGTH=32768 ollama serve") from None
        except self.sdk.NotFoundError:
            raise ModelError(f"{self.url} has no model called {self.model}. "
                             f"With Ollama:  ollama pull {self.model}") from None
        except self.sdk.OpenAIError as error:
            raise ModelError(f"The model server on this computer said: {error}") from error

    def _check_room(self) -> None:
        """Ollama cuts a text that is over its limit, 4096 tokens on most computers, and says nothing.
        It does tell its limit, once the model is loaded. Other servers don't know these two questions."""
        if (self.url, self.model) in self.roomy:
            return
        home, room = self.url.rstrip("/").removesuffix("/v1"), []
        try:
            load = urllib.request.Request(home + "/api/generate", json.dumps({"model": self.model}).encode(),
                                          {"Content-Type": "application/json"})
            urllib.request.urlopen(load, timeout=600).close()
            with urllib.request.urlopen(home + "/api/ps", timeout=10) as answer:
                room = [m["context_length"] for m in json.load(answer)["models"]
                        if m["name"].removesuffix(":latest") == self.model.removesuffix(":latest")]
        except (OSError, ValueError, LookupError, TypeError):
            pass
        if room and room[0] < ROOM:
            raise ModelError(f"Ollama is set to read only {room[0]} tokens at a time, and Rookie's texts are longer. "
                             "In the Ollama app, set the context length to 32k. Or start it like this:  "
                             "OLLAMA_CONTEXT_LENGTH=32768 ollama serve")
        self.roomy.add((self.url, self.model))

    def _ask(self, messages: list, longest: int, **extra):
        """Returns (reply, the message to keep in the conversation)."""
        self._check_room()
        started = time.monotonic()
        if self.effort == "low":            # as in the measured runs: every server has other values of its own
            extra = {"temperature": 0.7, "top_p": 0.8, "presence_penalty": 0, **extra}
        response = self._call(lambda: self.client.chat.completions.create(
            model=self.model, messages=messages, max_tokens=longest,
            reasoning_effort="none" if self.effort == "low" else self.effort, **extra))
        reply = _read_local(response)
        reply.seconds = time.monotonic() - started
        # A server that didn't tell its limit may still have cut the text.
        letters, read = sum(len(m.get("content") or "") for m in messages), response.usage.prompt_tokens
        if letters > read * (4.5 if read % 1024 == 0 else 7):       # English has about four letters to a token
            raise ModelError("The model server read only part of the text. Give it more room, for example:  "
                             "OLLAMA_CONTEXT_LENGTH=32768 ollama serve")
        return reply, response.choices[0].message.model_dump(exclude_none=True)

    def chat(self, system: str, tools: list):
        return _LocalChat(self, system, tools)

    def structured(self, system: str, prompt: str, schema: dict, effort: str = "high"):
        shape = {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}}
        reply, _ = self._ask([{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                             16000, response_format=shape)
        data = _object(reply.text)
        if data is None:
            raise ModelError(f"No usable answer from the model ({reply.stop}).")
        return data, reply


class _LocalChat:
    def __init__(self, owner: LocalModel, system: str, tools: list):
        self.owner = owner
        self.extra = {"parallel_tool_calls": True, "tools": [{"type": "function", "function": {
            "name": t["name"], "description": t["description"], "parameters": t["input_schema"],
            "strict": True}} for t in tools]} if tools else {}
        self.messages: list = [{"role": "system", "content": system}]

    def say(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def add_results(self, results: list) -> None:
        self.messages += [{"role": "tool", "tool_call_id": r.id, "content": r.content} for r in results]

    def step(self) -> Reply:
        reply, message = self.owner._ask(self.messages, 4000, **self.extra)
        if reply.stop in ("done", "tools"):
            self.messages.append(message)
        return reply


def _read_local(response) -> Reply:
    choice, usage = response.choices[0], response.usage
    calls = choice.message.tool_calls or []
    stop = "tools" if calls else "done"
    if choice.finish_reason not in ("stop", "tool_calls"):
        stop = "refused" if choice.finish_reason == "content_filter" else "cut_off"
    tool_calls = []
    if stop == "tools":
        tool_calls, stop = _tool_calls([(c.id, c.function.name, c.function.arguments) for c in calls])
    details = usage.prompt_tokens_details
    cached = (details.cached_tokens if details else 0) or 0
    name = re.split(r"[\\/]", response.model)[-1]       # llama.cpp gives the whole path of the file
    return Reply(text=(choice.message.content or "").strip(), tool_calls=tool_calls, stop=stop,
                 model=f"local/{name}",
                 usage=Usage(usage.prompt_tokens - cached, usage.completion_tokens, cached))


# ---------------------------------------------------------------- saved answers

class SavedModel:
    """Records a model's answers, or replays them with no key (what CI does)."""

    _lock = threading.Lock()            # shared: two recorders may write the same file

    def __init__(self, path: Path, inner=None):
        self.path = Path(path)
        self.inner = inner              # None means replay
        self.model = inner.model if inner else "saved answers"
        self._answers: dict = {row["key"]: row["value"] for row in saved_rows(self.path) if "key" in row}

    @staticmethod
    def key(request) -> str:
        text = json.dumps(request, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()[:24]

    def lookup(self, key: str) -> dict:
        if key not in self._answers:
            raise ModelError("No saved answer for this request. To save them again, run the same command with "
                             "--answers record.")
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


def saved_rows(path: Path) -> list[dict]:
    try:
        return read(path) if path.exists() else []
    except ValueError:                  # half a line, for example, if the computer went off while saving
        raise Trouble(f"{path} is damaged. To save the answers again:  {COMMAND} drill --answers record") from None


def saved_meta(path: Path = SAVED_ANSWERS) -> dict | None:
    rows = saved_rows(path)
    return rows[0].get("meta") if rows else None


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
    elif sys.version_info < (3, 10):
        raise NoModel(f"Python {sys.version_info[0]}.{sys.version_info[1]} is too old for the AI packages. "
                      "A newer one is at https://www.python.org/downloads/")
    elif settings.provider == "openai":
        inner = OpenAIModel(name, effort)
    elif settings.provider == "local":
        inner = LocalModel(name, effort)
    else:
        inner = AnthropicModel(name, effort)
    return SavedModel(SAVED_ANSWERS, inner) if answers == "record" else inner
