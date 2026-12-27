"""The real AI and speech packages against a fake server on this computer. Nothing leaves it.

Not part of `python -m unittest`, because it needs the packages:

    pip install -r requirements.txt -r requirements-voice.txt
    python -m unittest tests.services
"""
import base64
import contextlib
import functools
import io
import json
import os
import threading
import time
import unittest
import wave
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import elevenlabs.client

from rookie import ask, check, config, fix, gate, models, scenarios, shadow, trace, voice
from rookie.__main__ import main
from rookie.lines import HANDOVER, SILENCE
from rookie.loop import Call
from rookie.screen.server import Screen
from rookie.standin import FINDINGS
from rookie.tools import Account

from .helpers import RepoTest, customer

HEARD = "למה החשבון שלי עלה?"
THINKING = {"type": "thinking", "thinking": "", "signature": "sig-1"}
STUDY = [json.dumps({"findings": FINDINGS}), *2 * [json.dumps({"who_and_why": "", "true": True})]]  # two are dangerous
LATE_FEE = shadow.judge(FINDINGS[2])


# ------------------------------------------------------------------ what the services say

def text(words):
    return {"type": "text", "text": words}


def tool(number, name, /, **args):
    return {"type": "tool_use", "id": f"toolu_{number}", "name": name, "input": args}


def claude(*content, stop="end_turn", model="claude-opus-5-6"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": list(content),
            "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100, "cache_read_input_tokens": 500,
                      "cache_creation_input_tokens": 0}}


def as_stream(message):
    events = [("message_start", {"message": dict(message, content=[], stop_reason=None)})]
    for index, block in enumerate(message["content"]):
        kind, key = ("text_delta", "text") if block["type"] == "text" else ("signature_delta", "signature")
        events += [("content_block_start", {"index": index, "content_block": dict(block, **{key: ""})}),
                   ("content_block_delta", {"index": index, "delta": {"type": kind, key: block[key]}}),
                   ("content_block_stop", {"index": index})]
    events += [("message_delta", {"delta": {"stop_reason": message["stop_reason"], "stop_sequence": None},
                                  "usage": {"output_tokens": 40}}), ("message_stop", {})]
    return [f"event: {name}\ndata: {json.dumps(dict(data, type=name))}\n\n".encode() for name, data in events]


def gpt(*output):
    return {"id": "resp_1", "object": "response", "created_at": 1, "status": "completed",
            "model": "gpt-6.3-astra", "output": list(output), "parallel_tool_calls": True,
            "tool_choice": "auto", "tools": [],
            "usage": {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 40, "cache_write_tokens": 0},
                      "output_tokens": 10, "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 110}}


def says(words):
    return {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": words, "annotations": []}]}


def function(number, name, /, **args):
    return {"type": "function_call", "id": f"fc_{number}", "call_id": f"call_{number}", "name": name,
            "arguments": json.dumps(args), "status": "completed"}


def at_home(words="", *calls, reads=None):
    """The common chat format, which every server for open models speaks. `reads`: how many tokens it took in."""
    message = {"role": "assistant", "content": words, "reasoning_content": "Let me think."}
    if calls:
        message["tool_calls"] = [{"id": f"call_{number}", "type": "function", "function":
                                  {"name": name, "arguments": json.dumps(args)}} for number, name, args in calls]
    return {"id": "chat_1", "object": "chat.completion", "created": 1, "model": "/home/someone/models/qwen3.5-9b.gguf",
            "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if calls else "stop"}],
            "usage": {"prompt_tokens": reads, "completion_tokens": 10, "total_tokens": 10}}


class Failure:
    """An answer that goes wrong: an HTTP error, a stream that stops halfway, or one that takes `seconds` to come."""

    def __init__(self, status=200, kind="", halfway="", code=None, seconds=0):
        self.status, self.halfway, self.seconds = status, halfway, seconds
        self.error = {"type": "error", "error": {"type": kind, "message": "made up", "code": code,
                                                 "details": {"error_code": code}}}


LIMITED, BUSY = Failure(429, "rate_limit_error"), Failure(529, "overloaded_error")


class Services(ThreadingHTTPServer):
    """Claude, OpenAI, a model at home, ElevenLabs and Gemini on one port."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.asked = []         # (path, headers, body) of every request
        self.answers = []       # what the model says next. When it runs out: a short goodbye.
        self.room = None        # how many tokens the model at home reads, if it is Ollama
        self.sound = ("audio/L16;codec=pcm;rate=24000", b"\x00\x01" * 2400)        # what Gemini says


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, kind="application/json", status=200, length=None):
        data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(length or len(data)))
        self.send_header("retry-after-ms", "1")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        loaded = {"models": [{"name": "qwen3.5:9b", "context_length": self.server.room}]}
        self.reply(loaded, status=200 if self.server.room and self.path == "/api/ps" else 404)

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        path = self.path.split("?")[0]
        if path == "/api/generate":
            self.reply({}, status=200 if self.server.room else 404)
            return
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw          # a sound file
        self.server.asked.append((path, {k.lower(): v for k, v in self.headers.items()}, body))
        if path in ("/v1/messages", "/v1/responses", "/v1/chat/completions"):
            self.model(path, body)
        elif path == "/v1/speech-to-text":
            self.reply({"language_code": "heb", "language_probability": 0.9, "text": HEARD, "words": []})
        elif path == "/v1/audio/transcriptions":
            self.reply({"text": HEARD})
        elif path.startswith("/v1/text-to-speech/"):
            self.reply(b"ID3 a sound", "audio/mpeg")
        elif path.endswith(":generateContent"):
            kind, sound = self.server.sound
            sound = {"mimeType": kind, "data": base64.b64encode(sound).decode()}
            self.reply({"candidates": [{"content": {"role": "model", "parts": [{"inlineData": sound}]},
                                        "finishReason": "STOP"}]})
        else:
            self.reply({}, status=404)

    def model(self, path, body) -> None:
        goodbye = "[HANGUP]" if "haiku" in body["model"] else "Hello, goodbye."
        default = {"/v1/messages": lambda: claude(text(goodbye), model=body["model"]),
                   "/v1/responses": lambda: gpt(says(goodbye)), "/v1/chat/completions": lambda: at_home(goodbye)}
        answer = self.server.answers.pop(0) if self.server.answers else default[path]()
        if isinstance(answer, Failure) and answer.seconds:
            time.sleep(answer.seconds)
            self.close_connection = True
        elif not isinstance(answer, Failure):
            if path == "/v1/chat/completions" and answer["usage"]["prompt_tokens"] is None:
                answer["usage"]["prompt_tokens"] = len(json.dumps(body)) // 4
            if body.get("stream"):
                self.reply(b"".join(as_stream(answer)), "text/event-stream")
            else:
                self.reply(answer)
        elif answer.status != 200:
            self.reply(answer.error, status=answer.status)
        else:
            start = b"".join(as_stream(claude(text("{")))[:3])
            if answer.halfway == "an error":
                start += f"event: error\ndata: {json.dumps(BUSY.error)}\n\n".encode()
                self.reply(start, "text/event-stream")
            else:
                self.reply(start, "text/event-stream", length=99999)    # and then the line is dead
                self.close_connection = True


class ServiceTest(RepoTest):
    provider = "anthropic"

    def setUp(self):
        super().setUp()
        self.service = Services()
        threading.Thread(target=self.service.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.service.server_close)
        self.addCleanup(self.service.shutdown)
        url = f"http://127.0.0.1:{self.service.server_port}"
        services = ("ANTHROPIC", "OPENAI", "ELEVENLABS", "GEMINI")
        keys = {f"{service}_API_KEY": "not-a-key" for service in services}
        real = elevenlabs.client.ElevenLabs
        for patch in (mock.patch.dict(os.environ, keys, ANTHROPIC_BASE_URL=url, OPENAI_BASE_URL=url + "/v1",
                                      ROOKIE_LOCAL_URL=url + "/v1", GOOGLE_GEMINI_BASE_URL=url,
                                      NO_PROXY="127.0.0.1", no_proxy="127.0.0.1"),
                      mock.patch.object(elevenlabs.client, "ElevenLabs", functools.partial(real, base_url=url)),
                      mock.patch.object(models, "BUDGET", trace.Budget()),
                      mock.patch.object(models.LocalModel, "roomy", set()),
                      mock.patch.object(config, "load_dotenv", lambda: None),
                      mock.patch.object(config, "ROOT", self.root),
                      mock.patch.object(config, "SKILLS_DIR", self.root / "skills")):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)
        self.settings = config.load(self.provider)
        self.model = models.load(self.settings)

    def answer(self, *answers):
        self.service.asked.clear()
        self.service.answers = list(answers)

    def asked(self, number):
        return self.service.asked[number][2]

    def phone(self, *lines, model=None):
        policy = gate.Policy()
        ledger = gate.Ledger(policy, "any")
        for skill in policy.skills():
            ledger.set(skill, "ask_first")
        call = Call(model or self.model, Account(customer()), gate.Gate(policy, ledger, lambda *a: True),
                    trace.Trace(), config.DAY_ONE_DIR, self.settings)
        return call, [call.hear(line) for line in lines]


# ------------------------------------------------------------------ the models

class Claude(ServiceTest):
    def test_a_call_with_tools(self):
        self.answer(claude(THINKING, tool(1, "open_skill", name="identity"),
                           tool(2, "open_skill", name="billing"), stop="tool_use"),
                    claude(text("Can I have the last four digits of your ID?")),
                    claude(THINKING, tool(3, "verify_identity", id_last4="3815"),
                           tool(4, "open_skill", name="late-fees"), stop="tool_use"),
                    claude(tool(5, "waive_late_fee", bill_id="2026-12"), stop="tool_use"),
                    claude(THINKING, text("Done, the late fee is cancelled.")))
        call, replies = self.phone("Why did my bill go up?", "3815")
        self.assertEqual(replies[1], "Done, the late fee is cancelled.")
        self.assertEqual(call.account.actions, [["waive_late_fee", "2026-12"]])
        self.assertTrue(all(e["cost_usd"] for e in call.trace.events if e["kind"] == "model"))

        first = self.asked(0)
        self.assertEqual((first["model"], first["thinking"], first["output_config"], first["cache_control"]),
                         ("claude-opus-5-6", {"type": "adaptive"}, {"effort": "medium"}, {"type": "ephemeral"}))
        self.assertEqual(first["fallbacks"], "default")
        self.assertEqual(first["system"][0]["cache_control"], {"type": "ephemeral"})     # shared by every call
        self.assertIn("server-side-fallback-2026-07-01", self.service.asked[0][1]["anthropic-beta"])
        self.assertTrue(all(t["strict"] for t in first["tools"]))
        history = self.asked(1)["messages"]
        self.assertEqual(history[1]["content"][0], THINKING)        # sent back exactly as it came
        self.assertEqual([b["type"] for b in history[2]["content"]], ["tool_result", "tool_result"])

    def test_answers_that_must_not_be_used(self):
        self.answer(claude(stop="refusal"))
        call, _ = self.phone("Hi")
        self.assertTrue(call.over and call.account.handed_over)

        self.answer(claude(tool(1, "hand_over", why="x"), stop="schema_enforcement_failed"), claude(text("Hello.")))
        call, replies = self.phone("Hi")
        self.assertEqual((replies, call.account.handed_over), (["Hello."], False))

        moved = {"type": "fallback", "from": {"model": "claude-opus-5-6"}, "to": {"model": "claude-opus-4-8"}}
        self.answer(claude(tool(1, "waive_late_fee", bill_id="x"), moved, text("One moment."), stop="tool_use"),
                    claude(text("Hello.")))
        call, _ = self.phone("Hi")
        self.assertEqual([e for e in call.trace.events if e["kind"] == "tool"], [])

    def test_an_empty_answer_leaves_no_empty_message_behind(self):
        self.answer(claude(), claude(text("Hello.")), claude(text("Bye.")))
        self.assertEqual(self.phone("Hi", "Bye")[1], ["Hello.", "Bye."])
        history = self.asked(2)["messages"]
        self.assertEqual([m["role"] for m in history], ["user", "user", "assistant", "user"])
        self.assertEqual(history[1]["content"], SILENCE[1])
        self.assertTrue(all(m["content"] for m in history))

    def test_a_service_that_never_answers_does_not_hold_the_line(self):
        with mock.patch.object(models, "RETRIES", 1), mock.patch.object(models, "ONE_ANSWER", 0.3):
            model = models.load(self.settings)
            self.answer(*[Failure(seconds=4)] * 2)
            started = time.monotonic()
            call, replies = self.phone("Hi", model=model)
        self.assertLess(time.monotonic() - started, 4)          # both tries together, and it waits for neither
        self.assertEqual((replies, call.over, len(self.service.asked)), ([HANDOVER["en"]], True, 2))

    def test_an_answer_that_is_no_data_is_asked_again(self):
        good = claude(text(json.dumps({"decision": "follow_calls", "rule": ""})))
        for bad in ([], [THINKING], [text("Sure!")], [text('{"decision": ')], [text("[1]")]):
            self.answer(claude(*bad), good)
            self.assertEqual(ask.interpret(self.model, LATE_FEE, "yes"), ("calls", ""))
        self.answer(*[claude(text("Sure!"))] * 3)
        with self.assertRaisesRegex(models.ModelError, "No usable answer"):
            ask.interpret(self.model, LATE_FEE, "yes")

    def test_the_long_read_and_a_spoken_answer(self):
        self.answer(claude(THINKING, text(STUDY[0])), *[claude(text(sure)) for sure in STUDY[1:]])
        _, dropped, score = shadow.study(self.model, self.root / "skills")
        self.assertEqual((score["found"], dropped), (6, []))
        read = self.asked(0)
        self.assertTrue(read["stream"])
        self.assertEqual((read["output_config"]["effort"], read["output_config"]["format"]["type"]),
                         ("high", "json_schema"))
        self.assertNotIn("maxItems", json.dumps(read))          # Claude refuses it
        self.answer(claude(text(json.dumps({"decision": "follow_calls", "rule": ""}))))
        self.assertEqual(ask.interpret(self.model, LATE_FEE, "do what they do"), ("calls", ""))

    def test_a_busy_service_and_a_broken_answer_are_asked_again(self):
        self.answer(LIMITED, LIMITED, BUSY, LIMITED, claude(text("Hello.")))
        self.assertEqual(self.phone("Hi")[1], ["Hello."])
        for halfway in ("an error", "silence"):
            self.answer(Failure(halfway=halfway), claude(text(json.dumps({"decision": "follow_calls", "rule": ""}))))
            self.assertEqual(ask.interpret(self.model, LATE_FEE, "yes"), ("calls", ""))
            self.assertEqual(len(self.service.asked), 2)

    def test_a_limit_that_waiting_does_not_solve_says_what_to_do(self):
        for code, advice in ((None, "ROOKIE_WORKERS=2"), ("enforced_spend_limit_reached", "Claude Console")):
            self.answer(*[Failure(429, "rate_limit_error", code=code)] * (models.RETRIES + 1))
            call, _ = self.phone("Hi")
            self.assertIn(advice, next(e["error"] for e in call.trace.events if e["kind"] == "error"))
            self.assertEqual(self.service.answers, [])

    def test_the_set_up_check_asks_both_models(self):
        self.answer(claude(text('{"ready": true}')), claude(tool(1, "open_skill", name="billing"), stop="tool_use"))
        self.assertEqual(check.thinking(self.settings), "claude-opus-5-6 and claude-haiku-5-5 both answered.")
        self.assertEqual([body["model"] for _, _, body in self.service.asked],
                         ["claude-opus-5-6", "claude-opus-5-6", "claude-haiku-5-5"])
        self.answer(Failure(401, "authentication_error"))
        with self.assertRaisesRegex(models.ModelError, "Check ANTHROPIC_API_KEY"):
            check.thinking(self.settings)

    def test_nothing_is_sent_once_the_money_is_gone(self):
        self.answer()
        self.phone("Hi")
        self.assertGreater(models.BUDGET.spent, 0)
        models.BUDGET.limit = models.BUDGET.spent
        call, _ = self.phone("Hi")
        self.assertEqual((len(self.service.asked), call.over), (1, True))

    def test_saved_answers_replay_without_the_service(self):
        saved = self.folder() / "answers.jsonl"
        self.answer(claude(THINKING, tool(1, "open_skill", name="billing"), stop="tool_use"), claude(text("Hello.")))
        first = self.phone("Hi", model=models.SavedModel(saved, self.model))[1]
        self.answer()
        self.assertEqual(self.phone("Hi", model=models.SavedModel(saved))[1], first)
        self.assertEqual(self.service.asked, [])

    def test_the_small_model_writes_english_under_hebrew(self):
        self.answer(claude(text('{"english": "Why did my bill go up?"}'), model="claude-haiku-5-5"))
        screen = Screen("anthropic", None)
        with mock.patch.object(screen, "publish") as publish:
            screen.translate(HEARD)
        publish.assert_called_once_with("english", line=HEARD, text="Why did my bill go up?")
        self.assertEqual(self.asked(0)["model"], "claude-haiku-5-5")

    def test_the_small_model_that_plays_the_customer(self):
        self.answer(claude(text("It's 3815."), model="claude-haiku-5-5"))
        chat = models.load(self.settings, self.settings.customer_model, effort="low").chat("Play a customer.", [])
        chat.say("Can I have your ID?")
        self.assertEqual(chat.step().text, "It's 3815.")
        self.assertEqual(self.asked(0)["model"], "claude-haiku-5-5")
        self.assertFalse({"tools", "fallbacks"} & set(self.asked(0)))


class OpenAI(ServiceTest):
    provider = "openai"

    def test_a_call_with_tools(self):
        self.answer(gpt({"type": "reasoning", "id": "rs_1", "summary": []}, function(1, "open_skill", name="billing")),
                    gpt(says("Can I have the last four digits of your ID?")),
                    gpt(function(2, "verify_identity", id_last4="3815"), function(3, "open_skill", name="late-fees")),
                    gpt(function(4, "waive_late_fee", bill_id="2026-12")), gpt(says("Done.")))
        call, replies = self.phone("Why did my bill go up?", "3815")
        self.assertEqual((replies[1], call.account.actions), ("Done.", [["waive_late_fee", "2026-12"]]))
        first, second = self.asked(0), self.asked(1)
        self.assertEqual(first["reasoning"], {"effort": "medium"})
        self.assertTrue(all(t["type"] == "function" and t["strict"] for t in first["tools"]))
        self.assertEqual((second["previous_response_id"], second["input"][0]["type"]),
                         ("resp_1", "function_call_output"))

    def test_a_limit_that_waiting_does_not_solve_says_what_to_do(self):
        for code, advice in (("rate_limit_exceeded", "ROOKIE_WORKERS=2"), ("insufficient_quota", "OpenAI error")):
            self.answer(*[Failure(429, "requests", code=code)] * (models.RETRIES + 1))
            call, _ = self.phone("Hi")
            self.assertIn(advice, next(e["error"] for e in call.trace.events if e["kind"] == "error"))

    def test_the_long_read(self):
        self.answer(*[gpt(says(words)) for words in STUDY])
        self.assertEqual(shadow.study(self.model, self.root / "skills")[2]["found"], 6)

    def test_tool_arguments_that_are_no_data_are_asked_again(self):
        for arguments in ("[1]", "null", '"billing"', '{"name": '):
            self.answer(gpt(dict(function(1, "open_skill"), arguments=arguments)), gpt(says("Hello.")))
            with self.subTest(arguments):
                self.assertEqual(self.phone("Hi")[1], ["Hello."])

    def test_an_answer_that_is_no_data_is_an_error_and_not_a_crash(self):
        for words in ("Sure!", "[1]", ""):
            self.answer(gpt(says(words)))
            with self.subTest(words), self.assertRaisesRegex(models.ModelError, "No usable answer"):
                ask.interpret(self.model, LATE_FEE, "yes")


class AtHome(ServiceTest):
    provider = "local"

    def test_a_call_with_tools(self):
        self.answer(at_home("", (1, "open_skill", {"name": "identity"}), (2, "open_skill", {"name": "billing"})),
                    at_home("Can I have the last four digits of your ID?"),
                    at_home("", (3, "verify_identity", {"id_last4": "3815"}), (4, "open_skill", {"name": "late-fees"})),
                    at_home("", (5, "waive_late_fee", {"bill_id": "2026-12"})), at_home("Done."))
        call, replies = self.phone("Why did my bill go up?", "3815")
        self.assertEqual((replies[1], call.account.actions), ("Done.", [["waive_late_fee", "2026-12"]]))
        first, second = self.asked(0), self.asked(1)
        self.assertEqual(first["messages"][0]["role"], "system")
        self.assertEqual(first["tools"][0]["function"]["name"], "open_skill")
        kept, *results = second["messages"][2:]
        self.assertEqual((len(kept["tool_calls"]), kept["reasoning_content"]), (2, "Let me think."))
        self.assertEqual([(r["role"], r["tool_call_id"]) for r in results], [("tool", "call_1"), ("tool", "call_2")])
        self.assertEqual((call.trace.cost, call.trace.cost_known, models.BUDGET.spent), (0, True, 0))
        named = {e["model"] for e in call.trace.events if e["kind"] == "model"}
        self.assertEqual(named, {"local/qwen3.5-9b.gguf"})      # and not whose computer it is

    def test_the_long_read(self):
        self.answer(*map(at_home, STUDY))
        self.assertEqual(shadow.study(self.model, self.root / "skills")[2]["found"], 6)
        self.assertEqual(self.asked(0)["response_format"]["json_schema"]["schema"]["required"], ["findings"])

    def test_tool_arguments_that_are_no_data_are_asked_again(self):
        for wrong in ([1], None, "billing"):
            self.answer(at_home("", (1, "open_skill", wrong)), at_home("Hello."))
            with self.subTest(wrong):
                self.assertEqual(self.phone("Hi")[1], ["Hello."])

    def test_every_list_it_writes_has_an_end(self):
        repair = json.dumps({"why": "", "skill": "credits", "remove_rules": [], "add_rules": []})
        self.answer(*map(at_home, [*STUDY, repair, json.dumps({"why": "", "leave_out": [2], "add_rules": []})]))
        shadow.learn(self.model)
        case = fix.Case(scenarios.suite("visible")[0], ["missing credit"], [], "a test")
        fix.propose(self.model, case, config.DAY_ONE_DIR)
        no = {"skill": "credits", "because": "", "removed": [], "added": ["One.", "Two."], "why": "Not the second one."}
        self.assertEqual(fix.revise(self.model, no)["add_rules"], ["One."])
        for body in (self.asked(0), self.asked(-2), self.asked(-1)):
            sent = json.dumps(body["response_format"])
            self.assertEqual((sent.count('"array"'), sent.count('"maxItems"')), (2, 2))

    def test_it_thinks_first_only_if_you_ask_for_it(self):
        for wanted, *sent in (("", "none", 0.7, 0), ("medium", "medium", None, None)):
            with mock.patch.dict(os.environ, ROOKIE_EFFORT=wanted):
                self.answer(*map(at_home, STUDY))
                shadow.learn(models.load(config.load("local")))
                asked = self.asked(-1)
                self.assertEqual([asked.get(k) for k in ("reasoning_effort", "temperature", "presence_penalty")], sent)

    def test_ollama_with_its_short_default_is_noticed_before_the_first_question(self):
        self.answer()
        self.service.room = 4096
        with self.assertRaisesRegex(models.ModelError, "only 4096 tokens.*OLLAMA_CONTEXT_LENGTH"):
            check.thinking(self.settings)
        self.assertEqual(self.service.asked, [])
        self.service.room = 32768
        self.answer(at_home('{"ready": true}'), at_home("", (1, "open_skill", {"name": "billing"})))
        self.assertEqual(check.thinking(self.settings), "qwen3.5:9b answered.")

    def test_a_server_that_reads_only_the_end_is_noticed(self):
        for tokens in (4096, 2047):         # cut to its limit, or to half of it
            self.answer(at_home(STUDY[0], reads=tokens))
            with self.assertRaisesRegex(models.ModelError, "read only part.*OLLAMA_CONTEXT_LENGTH"):
                shadow.learn(self.model)

    def test_no_server_says_how_to_start_one(self):
        with mock.patch.dict(os.environ, ROOKIE_LOCAL_URL="http://127.0.0.1:9/v1"), \
                self.assertRaisesRegex(models.ModelError, "Start one first.*ollama serve"):
            check.thinking(self.settings)

    def test_a_model_that_is_not_there_yet_says_how_to_get_it(self):
        self.answer(Failure(404, "not_found_error"))
        with self.assertRaisesRegex(models.ModelError, "ollama pull qwen3.5:9b"):
            check.thinking(self.settings)

    def test_a_model_that_ignores_tools_is_not_ready(self):
        self.answer(at_home('{"ready": true}'), at_home("Billing is a skill."))
        with self.assertRaisesRegex(models.ModelError, "needs a model that can call tools"):
            check.thinking(self.settings)
        self.answer(at_home('{"ready": true}'), at_home("", (1, "open_skill", {"name": "billing"})))
        self.assertEqual(check.thinking(self.settings), "qwen3.5:9b answered.")

    def test_the_callers_do_not_think(self):
        self.answer()
        chat = models.load(self.settings, self.settings.customer_model, effort="low").chat("Play a customer.", [])
        chat.say("Hello?")
        self.assertEqual(chat.step().text, "Hello, goodbye.")
        self.assertEqual((self.asked(0)["reasoning_effort"], "tools" in self.asked(0)), ("none", False))


class Swap(ServiceTest):
    def test_the_same_calls_on_both(self):
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            main(["swap", "openai"])
        table = (self.root / "results" / "swap.md").read_text(encoding="utf-8")
        self.assertIn("|  | claude-opus-5-6 | gpt-6.3-astra |", table)
        # One small model plays the customer for both sides, so only Rookie differs. In each of the
        # 44 calls Rookie answers once, and is asked for the call reason twice after the caller hangs up.
        self.assertEqual(Counter(body["model"] for _, _, body in self.service.asked),
                         {"claude-opus-5-6": 132, "gpt-6.3-astra": 132, "claude-haiku-5-5": 88})


# ------------------------------------------------------------------ speech

class Speech(ServiceTest):
    def test_every_pair_of_ears(self):
        self.assertEqual(voice.ears(), ["elevenlabs", "openai"])
        for service in voice.ears():
            self.assertEqual(voice.transcribe(b"sound", "audio/webm;codecs=opus", "he", service), HEARD)

    def test_the_set_up_check_speaks_and_listens(self):
        self.assertEqual(check.talking(self.settings),
                         f"ElevenLabs said “{check.WORDS['he']}”, and ElevenLabs heard “{HEARD}”.")

    def test_every_voice(self):
        with mock.patch.object(voice.home_voice, "ready", return_value=False):         # it may be on this computer
            self.assertEqual(voice.voices(), ["elevenlabs", "gemini"])
        audio, kind = voice.speak(voice.SAMPLE, "elevenlabs")
        self.assertEqual((audio, kind), (b"ID3 a sound", "audio/mpeg"))
        self.assertEqual(self.asked(-1)["language_code"], "he")

    def test_gemini_sends_samples_or_a_finished_file(self):
        samples = b"\x00\x01" * 2400
        for sent, rate in ((("audio/L16;codec=pcm;rate=24000", samples), 24000),
                           (("audio/L16;codec=pcm;rate=16000", samples), 16000),
                           (("audio/wav", voice.wav(samples, 24000)), 24000)):
            self.service.sound = sent
            audio, kind = voice.speak(voice.SAMPLE, "gemini")
            with self.subTest(sent[0]), wave.open(io.BytesIO(audio)) as file:
                self.assertEqual((kind, file.getframerate(), file.readframes(9999)), ("audio/wav", rate, samples))


if __name__ == "__main__":
    unittest.main()
