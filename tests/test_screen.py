"""The screen's server: who may talk to it, and a call through it with no keys."""
import http.client
import json
import threading
import time
import unittest
from unittest import mock

from rookie import config, gate, models, skills, voice
from rookie.loop import GREETING
from rookie.screen import server

from .helpers import RepoTest


class Client:
    """Starts the server on a free port and talks to it as the page does."""

    def start(self, root=None):
        self.server = server.make_server("standin", None, 0, root)
        self.screen = self.server.RequestHandlerClass.screen
        self.seen = []
        self.screen.publish = lambda kind, **data: self.seen.append(dict(data, kind=kind))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        self.addCleanup(connection.close)
        if isinstance(body, dict):
            body = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        return response.status, response.read()

    def post(self, path, **body):
        """Presses a button and waits for the end of it, as the page does."""
        self.seen.clear()
        status, answer = self.request("POST", path, body)
        self.assertEqual(status, 200, answer)
        answer = json.loads(answer)
        limit = time.monotonic() + 60
        while answer == {"started": True} and time.monotonic() < limit:
            answer = next((e["answer"] for e in self.seen if e["kind"] == "done"), answer)
            time.sleep(0.01)
        return answer


class ScreenServer(Client, unittest.TestCase):
    def setUp(self):
        patches = [mock.patch.object(config, "SKILLS_DIR", config.DAY_ONE_DIR),
                   mock.patch.object(voice, "voices", lambda: []),
                   mock.patch.object(voice, "ears", lambda: ["fake"])]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.start()

    def said(self, who):
        return [e["event"]["text"] for e in self.seen
                if e["kind"] == "trace" and e["event"]["kind"] == who]

    def test_only_this_computers_own_page_may_use_it(self):
        self.assertEqual(self.request("GET", "/")[0], 200)
        self.assertEqual(self.request("GET", "/state", Host="evil.example")[0], 403)
        for headers in ({"Origin": "http://evil.example", "Content-Type": "application/json"},
                        {"Content-Type": "text/plain"}):
            status, _ = self.request("POST", "/study", b"{}", **headers)
            self.assertEqual(status, 403)
        self.assertEqual(self.request("GET", "/../config.py")[0], 404)

    def test_a_spoken_call(self):
        self.request("POST", "/call", {"phone": "050-000-0001"})
        with mock.patch.object(voice, "transcribe", return_value="Why did my bill go up?"):
            status, _ = self.request("POST", "/audio", b"sound", **{"Content-Type": "audio/webm"})
        self.assertEqual(status, 200)
        self.request("POST", "/say", {"text": "3815"})
        self.assertEqual(self.said("caller"), ["Why did my bill go up?", "3815"])
        self.assertIn("late fee", self.said("rookie")[-1])

    def test_a_line_in_hebrew_gets_english_and_the_call_can_do_without(self):
        answers = [({"english": "Hello?"}, None), models.ModelError("too busy")]
        self.screen.small_model = mock.Mock(structured=mock.Mock(side_effect=answers))
        self.screen.show({"kind": "caller", "text": "שלום?"})
        while len(self.seen) < 2:
            time.sleep(0.01)
        self.assertEqual(self.seen[1], {"kind": "english", "line": "שלום?", "text": "Hello?"})
        self.screen.translate("שלום?")                # this time the service fails
        self.screen.show({"kind": "rookie", "text": "Hello."})
        self.assertEqual([e["kind"] for e in self.seen], ["trace", "english", "trace"])
        self.screen.translate(GREETING["he"])         # and Rookie's first line needs no service at all
        self.assertEqual(self.seen[-1]["text"], GREETING["en"])

    def test_the_call_waits_for_the_trainers_yes(self):
        answers = []
        waiting = threading.Thread(target=lambda: answers.append(
            self.screen.ask_trainer("give_credit", {"amount_ils": 30, "why": "x"}, "credits")))
        waiting.start()
        while not self.seen:
            time.sleep(0.01)
        self.request("POST", "/approval", {"id": self.seen[0]["id"], "allow": True})
        waiting.join(5)
        self.assertEqual(answers, [True])


class TrainingACopy(Client, RepoTest):
    """`train --screen`: a reviewer's own Rookie, with no git and nothing changed in the repo."""

    def setUp(self):
        super().setUp()
        self.copy = self.folder()
        skills.copy_folder(config.DAY_ONE_DIR, self.copy / "skills")
        ledger = gate.Ledger(gate.Policy(), "stand-in")
        for skill in ledger.data:
            ledger.set(skill, "ask_first")
        self.start(self.copy)
        self.screen.ask_trainer = lambda *a: True
        self.before = {p: p.read_bytes() for p in config.SKILLS_DIR.glob("*.md")}

    def bad_call(self):
        self.post("/call", phone="050-000-0003")
        for line in ("Why did I pay more this month?", "5561", "Thanks, bye."):
            self.post("/say", text=line)
        self.post("/hangup")
        return self.post("/review", chosen=["usage_alert"], reason="extra_data")

    def test_a_mistake_is_fixed_in_the_copy_only(self):
        self.assertEqual(self.bad_call()["problems"], ["missing usage_alert"])
        self.post("/fix")
        turned_down = self.screen.proposal.added[0].text
        self.post("/reject", why="Say that it is free.")
        self.assertIn(turned_down, self.screen.state()["mistake"]["note"])
        self.assertIsNone(self.screen.state()["waiting"])
        self.post("/fix")
        waiting = self.screen.state()["waiting"]["text"]
        self.assertIn("Say that it is free.", waiting)
        self.assertIn("| the failed call | no | yes |", waiting)
        self.post("/approve")
        self.assertIn("mistake R001]", (self.copy / "skills" / "data-usage.md").read_text("utf-8"))
        self.assertTrue((self.copy / "tests" / "regressions" / "R001.json").exists())
        self.assertIsNone(self.screen.state()["mistake"])
        self.assertIn("No fix is waiting", self.post("/approve")["error"])
        self.assertEqual({p: p.read_bytes() for p in config.SKILLS_DIR.glob("*.md")}, self.before)
