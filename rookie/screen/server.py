"""The page where you teach Rookie, call it, and read its repairs.

It listens on 127.0.0.1 only, and runs the same code as the commands: the call
loop, the study, the three questions and the repair. Events reach the page as
server-sent events.
"""
from __future__ import annotations

import contextlib
import dataclasses
import json
import queue
import re
import threading
import time
import traceback
from functools import cached_property
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import ask, config, drill, fix, gate, models, pulls, shadow, skills, voice, words
from ..loop import GREETING, Call
from ..tools import REASONS, Account, customers
from ..trace import Trace
from .pages import page_files, stay, tour_page

OPENING = "Hi, it's Rookie. My first shift starts in an hour and something doesn't add up. "
THANKS = "Thank you. I wrote that down."
ENGLISH = {"type": "object", "properties": {"english": {"type": "string"}}, "required": ["english"],
           "additionalProperties": False}
MAX_BODY = 15_000_000
SLOW = {"/study", "/fix", "/approve"}         # can take minutes, so the page hears the end as an event


class Refused(config.Trouble):
    pass


def recorded_calls() -> list[dict]:
    text = (config.WORLD_DIR / "calls.md").read_text(encoding="utf-8")
    blocks = re.split(r"^## ", text, flags=re.M)[1:]
    return [{"id": b.split()[0], "title": b.split("\n", 1)[0],
             "lines": [line for line in b.split("\n")[1:] if line.strip()]} for b in blocks]


def handbook() -> list[dict]:
    text = (config.WORLD_DIR / "handbook.md").read_text(encoding="utf-8")
    parts = [part.split("\n", 1) for part in re.split(r"^## H-\d+ ", text, flags=re.M)[1:]]
    return [{"title": title, "lines": [{"id": number, "text": line} for number, line
             in re.findall(r"^- (H-\d+\.\d+) (.+)$", lines, re.M)]} for title, lines in parts]


def chosen(findings: list) -> list[str]:
    return [f["title"] for f in ask.pick(findings)]


class Screen:
    """One trainer, one thing at a time.

    With a `root`, it trains the private copy in that folder: an approved fix is
    kept there, with no git and no pull request.
    """

    def __init__(self, provider: str | None, model: str | None, root: Path | None = None):
        self.settings = config.load(provider, model)
        self.private = root is not None
        self.root = root or config.ROOT
        self.skills_dir = root / "skills" if root else config.SKILLS_DIR
        self.proposal: fix.Repair | None = None     # waiting for an answer, on a private copy
        self.busy = threading.Lock()
        self.listeners: set = set()
        self.sounds: list = []
        self.to_say: queue.Queue = queue.Queue()
        self.turn = 0                               # goes up when what is still to be said no longer matters
        self.mouth: threading.Thread | None = None
        self.approvals: dict = {}
        self.call = self.finished = None
        self.language = "en"

    @cached_property
    def model(self):                     # built on first use, so the page loads without a key
        return models.load(self.settings)

    @cached_property
    def lacks(self) -> dict | None:
        """What is missing before Rookie can think, and three ways to go on. Usually nothing."""
        try:
            _ = self.model
        except models.NoModel as error:
            return {"why": str(error), "ways": models.ways()}
        return None

    @cached_property
    def small_model(self):               # plays the test callers, and puts English under Hebrew
        return models.load(self.settings, self.settings.customer_model, effort="low")

    def publish(self, kind: str, **data) -> None:
        for inbox in list(self.listeners):
            inbox.put({"kind": kind, **data})

    # ------------------------------------------------------------ the voice

    def wake(self) -> None:
        if self.mouth is None:
            self.mouth = threading.Thread(target=self.talk, daemon=True)
            self.mouth.start()

    def speak(self, text: str) -> None:
        """Rookie says this out loud. The sound is made on the side, so that nothing waits for it."""
        self.wake()
        self.to_say.put((self.turn, text))

    def hush(self) -> None:
        self.turn += 1

    def talk(self) -> None:
        with contextlib.suppress(voice.VoiceError):         # if it can't speak, the first line will say why
            voice.warm_up(GREETING["en"])
        while True:
            turn, text = self.to_say.get()
            for part in voice.breaths(text):
                if turn == self.turn:
                    url = self.sound(part)
                if turn == self.turn:                # the caller may have said something in the meantime
                    self.publish("sound", url=url, text=part)

    def sound(self, text: str) -> str | None:
        """Where the page finds the sound, or None: then the browser says it with its own voice."""
        if not voice.voices(text):
            return None
        try:
            audio = voice.speak(text)
        except voice.VoiceError as error:
            self.publish("problem", text=str(error))
            return None
        self.sounds.append(audio)
        return f"/sound/{len(self.sounds) - 1}"

    def state(self) -> dict:
        folder = config.state_dir()

        def saved(name, default=None):
            path = folder / name
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

        policy = gate.Policy()
        ledger = gate.Ledger(policy, self.settings.model)
        findings, mistake = saved("findings.json", []), saved("mistake.json")
        return {
            "private": self.private, "busy": self.busy.locked(),
            "model": self.settings.model, "stand_in": self.settings.provider == "standin",
            "lacks": self.lacks, "ears": voice.ears(),
            "customers": customers(), "calls": recorded_calls(), "handbook": handbook(),
            "skills": [dataclasses.asdict(skill) for skill in skills.load_all(self.skills_dir).values()],
            "levels": {s: ledger.level(s) for s in policy.skills()}, "level_names": gate.LEVELS,
            "choices": list(words.CHANGES.items()), "reasons": list(REASONS),
            "findings": findings, "score": shadow.score(findings) if findings else None,
            "chosen": chosen(findings),
            "answers": saved("answers.json", []),
            "mistake": mistake and {k: mistake[k] for k in ("problems", "origin", "note", "failed_at")},
            "waiting": self.waiting(), "uncommitted": not self.private and pulls.learned(self.root),
            "scores": self.scores(),
        }

    def waiting(self) -> dict | None:
        """The fix that needs the trainer's yes or no."""
        if self.private:
            return {"text": pulls.text(self.proposal)} if self.proposal else None
        for record in pulls.pending()[-1:]:
            return dict(record, text=Path(record["body"]).read_text(encoding="utf-8"))
        return None

    def scores(self) -> dict | None:
        """The last comparison: the hidden test calls with each step of knowledge. The stand-in keeps its own."""
        own = config.state_dir() / "results" / "scores.json"
        stand_in = self.settings.provider == "standin" and own.exists()
        path = own if stand_in else config.ROOT / "results" / "scores.json"
        if not path.exists():
            return None
        return {**drill.by_step(json.loads(path.read_text(encoding="utf-8"))), "stand_in": stand_in}

    # ------------------------------------------------------------ the phone

    def start_call(self, phone: str, language: str) -> None:
        record = next((c for c in customers() if c["phone"] == phone), None)
        if record is None:
            raise Refused("No such customer.")
        self.hang_up()
        policy = gate.Policy()
        trace = Trace(None, self.show)
        trace.path = config.state_dir() / "traces" / f"{trace.id}.jsonl"
        trace.path.parent.mkdir(parents=True, exist_ok=True)
        ledger = gate.Ledger(policy, self.model.model)
        self.call = Call(self.model, Account(record), gate.Gate(policy, ledger, self.ask_trainer),
                         trace, self.skills_dir, self.settings)
        self.language = language if language in GREETING else "en"
        self.show({"kind": "rookie", "text": GREETING[self.language]})

    def show(self, event: dict) -> None:
        """Every step of the call goes to the page. The sound follows, and the English for a line in Hebrew."""
        self.publish("trace", event=event)
        if event["kind"] == "rookie":
            self.speak(event["text"])
        if event["kind"] in ("caller", "rookie") and config.HEBREW.search(event["text"]):
            threading.Thread(target=self.translate, args=(event["text"],), daemon=True).start()

    def translate(self, line: str) -> None:
        if line == GREETING["he"]:                   # its own words need no model: a small one wrote "Rocky"
            self.publish("english", line=line, text=GREETING["en"])
            return
        try:
            data, _ = self.small_model.structured("Translate this line from a phone call into natural English.",
                                                  line, ENGLISH, effort="low")
        except (models.ModelError, ValueError):      # the stand-in cannot translate
            return                                   # a call matters more than its subtitles
        self.publish("english", line=line, text=data["english"])

    def say(self, text: str) -> None:
        if not self.call or self.call.over:
            raise Refused("Start a call first.")
        self.hush()
        self.call.hear(text.strip())

    def hang_up(self) -> None:
        self.hush()
        if not self.call:
            return
        self.call.wrap_up()
        account = self.call.account
        self.call.trace.log("call_end", actions=account.actions, reason=account.reason,
                            handed_over=account.handed_over, violations=account.violations,
                            at=time.time())
        self.finished, self.call = self.call, None

    def ask_trainer(self, action: str, args: dict, skill: str) -> bool:
        """The permission check waits here while the trainer decides on the page."""
        number = str(time.monotonic_ns())
        waiting = self.approvals[number] = {"event": threading.Event(), "allow": False}
        self.publish("approval", id=number, text=words.describe(action, args), skill=skill)
        waiting["event"].wait(120)          # no answer means no
        del self.approvals[number]
        self.publish("approval_done", id=number, allow=waiting["allow"])
        return waiting["allow"]

    def answer_approval(self, number: str, allow: bool) -> None:
        waiting = self.approvals.get(number)
        if waiting:
            waiting["allow"] = allow is True
            waiting["event"].set()

    def review(self, data: dict) -> dict:
        if not self.finished:
            raise Refused("There is no finished call to review.")
        chosen = [name for name in words.CHANGES if name in data.get("chosen", [])]
        case, lowered, blocked = fix.report_mistake(
            self.finished.trace.events, chosen, data.get("reason"), bool(data.get("handover")),
            str(data.get("note", "")).strip(), self.model.model, self.root)
        return {"problems": case.problems, "lowered": lowered, "blocked": blocked}

    # ------------------------------------------------------------ study and questions

    def study(self) -> None:
        self.publish("studying")
        findings, _, result = shadow.study(self.model, self.skills_dir,
                                           lambda text: self.publish("looking_again", text=text))
        self.publish("findings", findings=findings, score=result, chosen=chosen(findings))

    def next_question(self) -> None:
        findings_file = config.state_dir() / "findings.json"
        if not findings_file.exists():
            raise Refused("Rookie has not studied the calls yet.")
        questions = ask.pick(json.loads(findings_file.read_text(encoding="utf-8")))
        done = len(ask.load())
        self.hush()
        if done >= len(questions):
            self.publish("interview_done", text=THANKS)
            self.speak(THANKS)
            return
        finding = questions[done]
        text = (OPENING if done == 0 else "") + ask.question(finding)
        self.publish("question", number=done + 1, total=len(questions), text=text, skill=finding["skill"],
                     handbook=ask.broken_line(finding), habit=finding["habit"], calls=finding["calls"],
                     costs=finding["customer_pays_less"])
        self.speak(text)

    def answer(self, choice: str, words: str) -> None:
        findings = json.loads((config.state_dir() / "findings.json").read_text(encoding="utf-8"))
        questions, answers = ask.pick(findings), ask.load()
        if len(answers) >= len(questions):
            raise Refused("All the questions are answered.")
        finding = questions[len(answers)]
        if choice == "calls":
            decision, rule, said = "calls", "", "Do what the representatives do."
        elif choice == "handbook":
            decision, rule, said = "handbook", "", "Follow the handbook."
        elif words.strip():
            decision, rule = ask.interpret(self.model, finding, words.strip())
            said = words.strip()
        else:
            raise Refused("I did not catch an answer.")
        answer = ask.record(finding, decision, rule, said)
        ask.apply([answer], self.skills_dir)
        ask.save(answers + [answer])
        self.publish("answered", answer=answer)
        self.next_question()

    # ------------------------------------------------------------ repair

    def repair(self, open_pr: bool) -> None:
        if not self.private:
            pulls.check_ready(self.root, open_pr)
        case = fix.saved_mistake(self.root)
        if case is None:
            raise Refused("No mistake is waiting to be fixed.")
        callers = None if self.settings.provider == "standin" else self.small_model
        result = fix.repair(case, self.settings, self.model, callers, self.root,
                            progress=lambda step, **data: self.publish("fix", step=step, **data))
        if not result.ok:
            self.publish("fix", step="failed", attempts=result.attempts)
            return
        record = {"branch": None, "url": None}
        if self.private:
            self.proposal = result
        else:
            record = pulls.publish(result, self.root, open_pr)
        self.publish("fix", step="published", branch=record["branch"], url=record["url"],
                     body=pulls.text(result))

    def approve(self) -> None:
        if self.private:
            if not self.proposal:
                raise Refused("No fix is waiting for your answer.")
            fix.apply_here(self.proposal, self.root)
            (config.state_dir() / "mistake.json").unlink(missing_ok=True)
            record = {"skill": self.proposal.proposal["skill"], "approved_at": time.time(),
                      "failed_at": self.proposal.case.failed_at}
            self.proposal = None
        else:
            record = pulls.approve(
                root=self.root, progress=lambda step, **data: self.publish("fix", step=step, **data))
        self.publish("fix", step="approved", waited=pulls.waiting_time(record),
                     **self.trust(record["skill"]))

    def trust(self, skill: str) -> dict:
        ledger = gate.Ledger(gate.Policy(), self.settings.model)
        return {"skill": skill, "level": ledger.level(skill) if skill in ledger.data else None}

    def reject(self, why: str) -> None:
        if not self.private:
            pulls.reject(why=why, root=self.root)
        elif self.proposal:
            fix.not_this(self.proposal.case.failed_at, self.proposal.change(), "trainer", why)
            self.proposal = None
        self.publish("fix", step="turned_down", why=why)

    # ------------------------------------------------------------ requests

    def work(self, path: str, kind: str, body: bytes, query: dict) -> tuple[dict, int]:
        """Does one thing and is free again. Problems are shown on the page."""
        try:
            answer, status = self.handle(path, kind, body, query), 200
        except config.Trouble as error:
            answer, status = {"error": str(error)}, 400
        except Exception as error:
            traceback.print_exc()
            answer, status = {"error": f"{type(error).__name__}: {error}"}, 500
        finally:
            self.busy.release()               # before answering, so a quick next click is not refused
        if path in SLOW:
            self.publish("done", path=path, answer=answer)
        return answer, status

    def handle(self, path: str, kind: str, body: bytes, query: dict) -> dict:
        data = json.loads(body or b"{}") if kind == "application/json" else {}
        if path == "/call":
            self.start_call(data.get("phone", ""), data.get("language", "en"))
        elif path == "/say":
            self.say(str(data.get("text", "")))
        elif path == "/audio" and kind.startswith("audio/"):
            answering = query.get("for") == ["question"]
            hint = "he" if not answering and self.language == "he" else None
            heard = voice.transcribe(body, kind, hint)
            if not heard:
                raise Refused("I did not catch that.")
            self.answer("own", heard) if answering else self.say(heard)
        elif path == "/hangup":
            self.hang_up()
        elif path == "/review":
            return self.review(data)
        elif path == "/level":
            policy = gate.Policy()
            if data.get("skill") not in policy.skills() or data.get("level") not in gate.LEVELS:
                raise Refused("No such skill or level.")
            gate.Ledger(policy, self.settings.model).set(data["skill"], data["level"])
        elif path == "/study":
            self.study()
        elif path == "/ring":
            self.next_question()
        elif path == "/answer":
            self.answer(str(data.get("choice", "")), str(data.get("text", "")))
        elif path == "/commit":
            pulls.commit_learning(self.root)
        elif path == "/fix":
            self.repair(data.get("pr") is True)
        elif path == "/approve":
            self.approve()
        elif path == "/reject":
            self.reject(str(data.get("why", "")).strip())
        else:
            raise Refused("No such thing.")
        return {}


class Handler(BaseHTTPRequestHandler):
    screen: Screen
    files: dict

    def log_message(self, *args):
        pass

    def _from_here(self) -> bool:
        """Only this computer's own page: stops other sites and DNS rebinding."""
        host = self.headers.get("Host") or ""
        return (host.rsplit(":", 1)[0] in ("127.0.0.1", "localhost")
                and self.headers.get("Origin") in (None, f"http://{host}"))

    def _send(self, code: int, body: bytes, kind: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")   # no other site may show it
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: dict, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if not self._from_here():
            self._json({"error": "Only from this computer."}, 403)
        elif path in self.files:
            file, kind = self.files[path]
            self._send(200, file.read_bytes(), kind)
        elif path == "/tour":
            self._send(200, tour_page(live=True), "text/html; charset=utf-8")
        elif path == "/events":
            self._stream()
        elif path == "/state":
            self._json(self.screen.state())
        elif re.fullmatch(r"/sound/\d+", path) and int(path[7:]) < len(self.screen.sounds):
            audio, kind = self.screen.sounds[int(path[7:])]
            self._send(200, audio, kind)
        else:
            self._json({"error": "Not found."}, 404)

    def _stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        inbox: queue.Queue = queue.Queue()
        self.screen.listeners.add(inbox)
        try:
            self.wfile.write(b": hello\n\n")
            while True:
                try:
                    line = f"data: {json.dumps(inbox.get(timeout=15), ensure_ascii=False)}\n\n"
                except queue.Empty:
                    line = ": still here\n\n"
                self.wfile.write(line.encode())
                self.wfile.flush()
        except (OSError, ValueError):
            pass                              # the page was closed
        finally:
            self.screen.listeners.discard(inbox)

    def do_POST(self) -> None:
        kind = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        # A form on another site cannot send these types without asking first.
        if not self._from_here() or not (kind == "application/json" or kind.startswith("audio/")):
            return self._json({"error": "Refused."}, 403)
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self._json({"error": "Too large."}, 413)
        body = self.rfile.read(length)
        url = urlsplit(self.path)
        if url.path == "/approval":           # answers a call that is busy waiting
            data = json.loads(body or b"{}")
            self.screen.answer_approval(str(data.get("id")), data.get("allow"))
            return self._json({})
        if not self.screen.busy.acquire(blocking=False):
            return self._json({"error": "Rookie is still busy with the last thing."}, 409)
        job = (url.path, kind, body, parse_qs(url.query))
        if url.path in SLOW:
            threading.Thread(target=self.screen.work, args=job, daemon=True).start()
            return self._json({"started": True})
        return self._json(*self.screen.work(*job))


def make_server(provider: str | None, model: str | None, port: int,
                root: Path | None = None) -> ThreadingHTTPServer:
    handler = type("Handler", (Handler,), {"screen": Screen(provider, model, root), "files": page_files()})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    return server


def serve(provider: str | None, model: str | None, port: int, open_browser: bool,
          root: Path | None = None) -> None:
    server = make_server(provider, model, port, root)
    server.RequestHandlerClass.screen.wake()
    stay("Rookie is waiting for its trainer" if root else "Rookie is waiting for you", server, open_browser)
