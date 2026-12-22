"""The screen's server: who may talk to it, and a call through it with no keys."""
import http.client
import json
import threading
import time
import unittest
from unittest import mock

from rookie import config, voice
from rookie.screen import server


class ScreenServer(unittest.TestCase):
    def setUp(self):
        patches = [mock.patch.object(config, "SKILLS_DIR", config.DAY_ONE_DIR),
                   mock.patch.object(voice, "voices", lambda: []),
                   mock.patch.object(voice, "ears", lambda: ["fake"])]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.server = server.make_server("standin", None, 0)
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
