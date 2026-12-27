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
import socket
import threading
import time
import traceback
import uuid
from functools import cached_property
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .. import ask, config, drill, fix, gate, models, pulls, shadow, skills, voice, words
from ..lines import ANYTHING_ELSE, ASK, BYE, GREETING, HANDOVER, HOW, I_LEARN, WHO_I_AM, WRITTEN_DOWN
from ..loop import Call
from ..tools import REASONS, Account, customers
from ..trace import Trace
from .pages import Server, page_files, stay, tour_page

OPENING = "Hi, it's Rookie. My first shift starts in an hour and something doesn't add up. "
THANKS = "Thank you. I wrote that down."
OWN_WORDS = {words["he"]: words["en"] for words in (GREETING, HOW, WHO_I_AM, I_LEARN, WRITTEN_DOWN, HANDOVER,
                                                    ANYTHING_ELSE, BYE, *ASK.values())}
ENGLISH = {"type": "object", "properties": {"english": {"type": "string"}}, "required": ["english"],
           "additionalProperties": False}
MAX_BODY = 15_000_000
MAX_WORDS = 2000                              # characters: more than two minutes of talking
KEPT_SOUNDS = 50                              # enough for one long answer. All of a day would fill the memory
SLOW = {"/study", "/fix", "/approve"}         # can take minutes, so the page hears the end as an event
ON_THE_CARD = ("problems", "origin", "note", "changed_mind", "failed_at")      # what the page shows of a mistake
# Events that a page opened in the middle of something still has to hear, and what they are part of.
PART_OF = {"trace": "call", "english": "call", "approval": "call", "approval_done": "call",
           "studying": "study", "looking_again": "study", "mistake": "repair", "fix": "repair"}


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


def text_of(words) -> str:
    """What someone typed or said. It ends up in files and in what a model reads, so no book, and no half letters."""
    if not isinstance(words, str):
        raise Refused("That is not text.")
    if len(words) > MAX_WORDS:
        raise Refused(f"That is too long. Say it in fewer than {MAX_WORDS:,} characters.")
    return words.encode("utf-8", "replace").decode().strip()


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
        self.run = uuid.uuid4().hex                 # a page notices that the program was started again
        self.telling = threading.Lock()
        self.listeners: set = set()
        self.told = 0                               # events so far
        self.so_far: dict = {"call": [], "study": [], "repair": []}
        self.sounds: dict = {}                      # the last ones, by number
        self.made = 0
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
        """Every open page hears this. What is still going on is kept for a page that opens in the middle of it."""
        with self.telling:
            self.told += 1
            event = (self.told, {"kind": kind, "at": time.time(), **data})
            if kind in PART_OF:
                self.so_far[PART_OF[kind]].append(event)
            for inbox in list(self.listeners):
                inbox.put(event)

    def listen(self, last: str | None = None) -> queue.Queue:
        """A page has opened, or found its way back. It hears first what it missed: `last` is what it heard last."""
        run, _, number = (last or "").rpartition("-")
        heard = int(number) if run == self.run and re.fullmatch(r"[0-9]{1,12}", number) else 0
        inbox: queue.Queue = queue.Queue()
        with self.telling:
            for event in sorted(e for part in self.so_far.values() for e in part if e[0] > heard):
                inbox.put(event)
            inbox.put((self.told, {"kind": "connected", "run": self.run}))
            self.listeners.add(inbox)
        return inbox

    def forget(self, part: str) -> None:
        with self.telling:
            self.so_far[part].clear()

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
        number, self.made = self.made, self.made + 1
        self.sounds[number] = audio
        self.sounds.pop(number - KEPT_SOUNDS, None)
        return f"/sound/{number}"

    def state(self) -> dict:
        policy = gate.Policy()
        ledger = gate.Ledger(policy, self.settings.model)
        findings = shadow.load() or []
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
            "answers": ask.load(), "mistake": self.mistake(),
            "waiting": self.waiting(), "uncommitted": not self.private and pulls.learned(self.root),
            "scores": self.scores(),
        }

    def mistake(self) -> dict | None:
        found = config.read_json(config.state_dir() / "mistake.json", dict)
        return found and {part: found.get(part) for part in ON_THE_CARD}

    def waiting(self) -> dict | None:
        """The fix that needs the trainer's yes or no."""
        if self.private:
            return {"text": pulls.text(self.proposal)} if self.proposal else None
        for record in pulls.pending()[-1:]:
            return dict(record, text=pulls.body(record))
        return None

    def scores(self) -> dict | None:
        """The last comparison: the hidden test calls with each step of knowledge. The stand-in keeps its own."""
        own = config.state_dir() / "results" / "scores.json"
        stand_in = self.settings.provider == "standin" and own.exists()
        found = config.read_json(own if stand_in else config.ROOT / "results" / "scores.json", dict)
        return found and {**drill.by_step(found), "stand_in": stand_in}

    # ------------------------------------------------------------ the phone

    def start_call(self, phone: str, language: str) -> None:
        record = next((c for c in customers() if c["phone"] == phone), None)
        if record is None:
            raise Refused("No such customer.")
        self.hang_up()
        self.forget("call")
        if self.so_far["repair"] and self.so_far["repair"][-1][1].get("step") == "approved":
            self.forget("repair")                    # that story is over
        self.language = language if language in GREETING else "en"
        policy = gate.Policy()
        trace = Trace(None, self.show)
        trace.path = config.state_dir() / "traces" / f"{trace.id}.jsonl"
        trace.path.parent.mkdir(parents=True, exist_ok=True)
        ledger = gate.Ledger(policy, self.model.model)
        self.call = Call(self.model, Account(record), gate.Gate(policy, ledger, self.ask_trainer),
                         trace, self.skills_dir, self.settings)
        self.show({"kind": "rookie", "text": GREETING[self.language]})

    def show(self, event: dict) -> None:
        """Every step of the call goes to the page. The sound follows, and the English for a line in Hebrew."""
        self.publish("trace", event=event, language=self.language)
        if event["kind"] == "rookie" and not (self.call and self.call.gone):         # else nobody would hear it
            self.speak(event["text"])
        if event["kind"] in ("caller", "rookie") and config.HEBREW.search(event["text"]):
            threading.Thread(target=self.translate, args=(event["text"],), daemon=True).start()

    def translate(self, line: str) -> None:
        if line in OWN_WORDS:                        # they need no model: a small one wrote "Rocky"
            self.publish("english", line=line, text=OWN_WORDS[line])
            return
        try:
            data, _ = self.small_model.structured("Translate this line from a phone call into natural English.",
                                                  line, ENGLISH, effort="low")
        except (models.ModelError, ValueError):      # the stand-in cannot translate
            return                                   # a call matters more than its subtitles
        self.publish("english", line=line, text=data["english"])

    def say(self, text: str) -> None:
        if not self.call:
            raise Refused("Start a call first.")
        if not text:
            raise Refused("I did not catch that.")
        self.hush()
        self.call.hear(text)
        if self.call.over:                           # a colleague has the call now. Rookie says so, and is gone
            self.end_call()

    def caller_left(self) -> None:
        """It can happen at any moment. If Rookie is at work, it stops after this step, and gets no yes any more."""
        if self.call:
            self.call.gone = True
        for number in list(self.approvals):
            self.answer_approval(number, False)

    def hang_up(self) -> None:
        self.hush()
        if self.call:
            self.call.wrap_up()
            self.end_call()

    def end_call(self) -> None:
        self.finished, self.call = self.call, None
        account = self.finished.account
        self.finished.trace.log("call_end", actions=account.actions, reason=account.reason,
                                handed_over=account.handed_over, violations=account.violations,
                                at=time.time())

    def set_level(self, skill: str, level: str) -> None:
        policy = gate.Policy()
        if skill not in policy.skills() or level not in gate.LEVELS:
            raise Refused("No such skill or level.")
        gate.Ledger(policy, self.settings.model).set(skill, level)

    def ask_trainer(self, action: str, args: dict, skill: str) -> bool:
        """The permission check waits here while the trainer decides on the page."""
        if self.call and self.call.gone:
            return False                             # nobody is on the line any more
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
        ticked = data.get("chosen")
        if not isinstance(ticked, list):
            raise Refused("“chosen” has to be a list.")
        changes = [name for name in words.CHANGES if name in ticked]
        reason, note = text_of(data.get("reason", "")), text_of(data.get("note", ""))
        case, lowered, blocked = fix.report_mistake(self.finished.trace.events, changes, reason,
                                                    data.get("handover") is True, note, self.model.model, self.root)
        self.reviewed()
        if case.problems:                            # the repair page starts afresh, too
            self.forget("repair")
        return {"problems": case.problems, "lowered": lowered, "blocked": blocked}

    def reviewed(self) -> None:
        """The trainer is done with the last call. A page that opens later does not ask about it again."""
        self.finished = None
        if not self.call:
            self.forget("call")

    # ------------------------------------------------------------ study and questions

    def study(self) -> None:
        self.publish("studying")
        try:
            findings, _, result = shadow.study(self.model, self.skills_dir,
                                               lambda text: self.publish("looking_again", text=text))
        finally:
            self.forget("study")
        self.publish("findings", findings=findings, score=result, chosen=chosen(findings))

    def questions(self) -> list:
        findings = shadow.load()
        if findings is None:
            raise Refused("Rookie has not studied the calls yet.")
        return ask.pick(findings)

    def next_question(self) -> None:
        questions, done = self.questions(), len(ask.load())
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

    def answer(self, choice: str, own: str) -> None:
        questions, answers = self.questions(), ask.load()
        if len(answers) >= len(questions):
            raise Refused("All the questions are answered.")
        finding = questions[len(answers)]
        if choice in words.SIDES:
            decision, rule, said = choice, "", words.SIDES[choice]
        elif own:
            decision, rule = ask.interpret(self.model, finding, own)
            said = own
        else:
            raise Refused("I did not catch an answer.")
        answer = ask.record(finding, decision, rule, said)
        ask.apply([answer], self.skills_dir)
        ask.save(answers + [answer])
        self.publish("answered", answer=answer)
        self.next_question()

    # ------------------------------------------------------------ repair

    def repair(self, open_pr: bool) -> None:
        if self.proposal:
            raise Refused("The last repair is still waiting for your answer.")
        if not self.private:
            pulls.check_ready(self.root, open_pr)
        case = fix.saved_mistake(self.root)
        if case is None:
            raise Refused("No mistake is waiting to be fixed.")
        callers = None if self.settings.provider == "standin" else self.small_model
        self.publish("mistake", mistake=self.mistake())
        try:
            result = fix.repair(case, self.settings, self.model, callers, self.root,
                                progress=lambda step, **data: self.publish("fix", step=step, **data))
        except Exception:
            self.publish("fix", step="stopped")
            raise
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
        if record.get("problem"):
            raise config.Trouble(record["problem"])

    def approve(self) -> None:
        if self.private:
            if not self.proposal:
                raise Refused("No fix is waiting for your answer.")
            result = self.proposal
            try:
                fix.apply_here(result, self.root)
            except fix.FixError as error:            # it was tested with other rules than there are now
                self.proposal = None
                self.publish("fix", step="rejected", attempt=result.attempts, why=str(error))
                raise
            self.proposal = None
            record = {"skill": result.proposal["skill"], "approved_at": time.time(),
                      "failed_at": result.case.failed_at}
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

    def work(self, path: str, data: dict) -> tuple[dict, int]:
        """Does one thing and is free again. Problems are shown on the page."""
        try:
            answer, status = self.handle(path, data), 200
        except config.Trouble as error:
            answer, status = {"error": str(error)}, 400
        except Exception as error:
            answer, status = went_wrong(error), 500
        finally:
            self.busy.release()               # before answering, so a quick next click is not refused
        if path in SLOW:
            self.publish("done", path=path, answer=answer)
        else:
            self.publish("free")
        return answer, status

    def handle(self, path: str, data: dict) -> dict:
        if path == "/call":
            self.start_call(text_of(data.get("phone", "")), text_of(data.get("language", "")))
        elif path == "/say":
            self.say(text_of(data.get("text", "")))
        elif path == "/audio" and "sound" in data:
            answering = data["for"] == "question"
            hint = "he" if not answering and self.language == "he" else None
            heard = text_of(voice.transcribe(data["sound"], data["type"], hint))
            if not heard:
                raise Refused("I did not catch that.")
            self.answer("own", heard) if answering else self.say(heard)
        elif path == "/hangup":
            self.hang_up()
        elif path == "/review":
            return self.review(data)
        elif path == "/study":
            self.study()
        elif path == "/ring":
            self.next_question()
        elif path == "/answer":
            self.answer(text_of(data.get("choice", "")), text_of(data.get("text", "")))
        elif path == "/commit":
            pulls.commit_learning(self.root)
        elif path == "/fix":
            self.repair(data.get("pr") is True)
        elif path == "/approve":
            self.approve()
        elif path == "/reject":
            self.reject(text_of(data.get("why", "")))
        else:
            raise Refused("No such thing.")
        return {}


def went_wrong(error: Exception) -> dict:
    """Not even the program knows what this is. The page says so, and the terminal shows all of it."""
    traceback.print_exception(type(error), error, error.__traceback__)
    return {"error": f"Something went wrong inside Rookie: {type(error).__name__}. The terminal says more."}


class Handler(BaseHTTPRequestHandler):
    screen: Screen
    files: dict
    timeout = 60                              # for a page that stops in the middle of a sentence

    def log_message(self, *args):
        pass

    def version_string(self) -> str:
        return "Rookie"

    def _answer(self, find) -> None:
        """Whatever happens, the page gets an answer that it can show."""
        try:
            find()
        except (ConnectionError, socket.timeout):
            self.close_connection = True      # the page was closed, or opened again, and nobody waits any more
        except config.Trouble as error:
            self._json({"error": str(error)}, 400 if isinstance(error, Refused) else 500)
        except Exception as error:
            self._json(went_wrong(error), 500)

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
        self._send(code, json.dumps(data).encode(), "application/json")

    def do_GET(self) -> None:
        self._answer(self._get)

    def do_POST(self) -> None:
        self._answer(self._post)

    def _get(self) -> None:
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
        else:
            number = re.fullmatch(r"/sound/([0-9]{1,9})", path)
            sound = number and self.screen.sounds.get(int(number[1]))
            if sound:
                self._send(200, *sound)
            else:
                self._json({"error": "Not found."}, 404)

    def _stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        inbox = self.screen.listen(self.headers.get("Last-Event-ID"))
        try:
            while True:
                try:
                    number, event = inbox.get(timeout=15)
                    line = f"id: {self.screen.run}-{number}\ndata: {json.dumps(event)}\n\n"
                except queue.Empty:
                    line = ": still here\n\n"
                self.wfile.write(line.encode())
                self.wfile.flush()
        except (OSError, ValueError):
            pass                              # the page was closed
        finally:
            self.screen.listeners.discard(inbox)

    def _post(self) -> None:
        kind = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        # A form on another site cannot send these types without asking first.
        if not self._from_here() or not (kind == "application/json" or kind.startswith("audio/")):
            return self._json({"error": "Refused."}, 403)
        length = self.headers.get("Content-Length") or "0"
        if not re.fullmatch(r"[0-9]{1,12}", length):
            return self._json({"error": "That length makes no sense."}, 400)
        if int(length) > MAX_BODY:
            return self._json({"error": "Too large."}, 413)
        url, body = urlsplit(self.path), self.rfile.read(int(length))
        if kind == "application/json":
            try:
                data = json.loads(body or b"{}")
            except (ValueError, RecursionError):
                data = None
            if not isinstance(data, dict):
                return self._json({"error": "That is not what the page would send."}, 400)
        else:
            data = {"sound": body, "type": kind, "for": parse_qs(url.query).get("for", [""])[0]}
        if url.path == "/approval":           # answers a call that is busy waiting
            self.screen.answer_approval(str(data.get("id")), data.get("allow"))
            return self._json({})
        if url.path == "/reviewed":
            self.screen.reviewed()
            return self._json({})
        if url.path == "/level":              # it counts at once, also while Rookie thinks about what to do
            self.screen.set_level(text_of(data.get("skill", "")), text_of(data.get("level", "")))
            return self._json({})
        patience = 0
        if url.path == "/hangup":
            self.screen.caller_left()
            patience = self.screen.settings.max_seconds       # until Rookie has finished its step
        if not self.screen.busy.acquire(timeout=patience):
            return self._json({"error": "Rookie is still busy with the last thing."}, 409)
        if url.path in SLOW:
            threading.Thread(target=self.screen.work, args=(url.path, data), daemon=True).start()
            return self._json({"started": True})
        return self._json(*self.screen.work(url.path, data))


def make_server(provider: str | None, model: str | None, port: int, root: Path | None = None) -> Server:
    return Server(port, type("Handler", (Handler,), {"screen": Screen(provider, model, root), "files": page_files()}))


def serve(provider: str | None, model: str | None, port: int, open_browser: bool,
          root: Path | None = None) -> None:
    server = make_server(provider, model, port, root)
    server.RequestHandlerClass.screen.wake()
    stay("Rookie is waiting for its trainer" if root else "Rookie is waiting for you", server, open_browser)
