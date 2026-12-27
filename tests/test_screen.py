"""The screen's server: who may talk to it, and a call through it with no keys."""
import http.client
import json
import socket
import sys
import threading
import time
from unittest import mock

from rookie import config, fix, gate, models, shadow, skills, standin, voice
from rookie.lines import ANYTHING_ELSE, ASK, GREETING, HANDOVER, HOW, WHO_I_AM, WRITTEN_DOWN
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

    def wait_for(self, condition):
        limit = time.monotonic() + 30
        while not condition():
            self.assertLess(time.monotonic(), limit, "it never happened")
            time.sleep(0.01)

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
        if answer == {"started": True}:
            self.wait_for(lambda: any(e["kind"] == "done" for e in self.seen))
            answer = next(e["answer"] for e in self.seen if e["kind"] == "done")
        return answer

    def open_page(self, last=None):
        """What a page hears that opens now, and how to go on from there."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        self.addCleanup(connection.close)
        connection.request("GET", "/events", headers={"Last-Event-ID": last} if last else {})
        lines, number, events = connection.getresponse(), None, []
        while not events or events[-1]["kind"] != "connected":
            line = lines.readline().decode()
            if line.startswith("id: "):
                number = line[4:].strip()
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
        return events[:-1], number


class ScreenServer(Client, RepoTest):
    def setUp(self):
        super().setUp()
        patches = [mock.patch.object(config, "SKILLS_DIR", config.DAY_ONE_DIR),
                   mock.patch.object(voice, "voices", lambda text="": []),
                   mock.patch.object(voice, "ears", lambda: ["fake"])]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.start()

    def steps(self):
        return [e["event"] for e in self.seen if e["kind"] == "trace"]

    def said(self, who):
        return [step["text"] for step in self.steps() if step["kind"] == who]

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
        self.wait_for(lambda: len(self.seen) == 2)
        self.assertEqual(self.seen[1], {"kind": "english", "line": "שלום?", "text": "Hello?"})
        self.screen.translate("שלום?")                # this time the service fails
        self.screen.show({"kind": "rookie", "text": "Hello."})
        self.assertEqual([e["kind"] for e in self.seen], ["trace", "english", "trace"])
        for words in GREETING, HOW, WHO_I_AM, WRITTEN_DOWN, HANDOVER, ANYTHING_ELSE, *ASK.values():     # without any
            self.screen.translate(words["he"])
            self.assertEqual(self.seen[-1]["text"], words["en"])

    def test_it_speaks_in_order_and_stops_when_the_caller_speaks(self):
        made = []

        def speak(text):
            made.append(text)
            if text == "Two.":
                self.screen.hush()                    # the caller says something while this sound is being made
            return b"sound", "audio/wav"
        with mock.patch.multiple(voice, voices=lambda text="": ["kokoro"], warm_up=mock.DEFAULT, speak=speak):
            self.screen.speak("One. Two. Three.")
            self.wait_for(lambda: "Two." in made)
            self.screen.speak("Four.")
            self.wait_for(lambda: self.seen and self.seen[-1].get("text") == "Four.")
        self.assertEqual(made, ["One.", "Two.", "Four."])
        self.assertEqual([(e["text"], e["url"]) for e in self.seen], [("One.", "/sound/0"), ("Four.", "/sound/2")])

    def test_without_a_model_it_says_what_to_do_before_anyone_calls(self):
        with mock.patch.dict(sys.modules, anthropic=None), mock.patch.object(models.sys, "version_info", (3, 12)):
            lacks = server.Screen("anthropic", None).state()["lacks"]
        self.assertIn("pip install -r requirements.txt", lacks["why"])
        self.assertEqual([way["title"].split()[0] for way in lacks["ways"]], ["Just", "With", "With"])
        self.assertTrue(lacks["ways"][0]["commands"][0].endswith("rookie tour"))      # the first one needs nothing
        self.assertIsNone(self.screen.state()["lacks"])                               # the stand-in is always there

    def test_the_call_waits_for_the_trainers_yes(self):
        answers = []
        waiting = threading.Thread(target=lambda: answers.append(
            self.screen.ask_trainer("give_credit", {"amount_ils": 30, "why": "x"}, "credits")))
        waiting.start()
        self.wait_for(lambda: self.seen)
        self.request("POST", "/approval", {"id": self.seen[0]["id"], "allow": True})
        waiting.join(5)
        self.assertEqual(answers, [True])

    def test_a_page_that_opens_in_the_middle_of_a_call_hears_all_of_it(self):
        del self.screen.publish                       # the real one
        self.assertEqual(self.open_page()[0], [])
        self.request("POST", "/call", {"phone": "050-000-0003", "language": "he"})
        self.request("POST", "/say", {"text": "Why did I pay more this month?"})
        told, number = self.open_page()
        calls = [e for e in told if e["kind"] == "trace"]
        self.assertEqual([e["event"]["kind"] for e in calls][:3], ["call_start", "rookie", "caller"])
        self.assertEqual({e["language"] for e in calls}, {"he"})
        self.assertAlmostEqual(calls[0]["at"], time.time(), delta=20)
        self.assertIn(GREETING["en"], [e["text"] for e in told if e["kind"] == "english"])
        self.assertEqual(self.open_page(number)[0], [])             # the connection was only lost for a moment
        self.request("POST", "/say", {"text": "Hello?"})
        self.assertEqual(self.open_page(number)[0][0]["event"]["text"], "Hello?")
        self.assertEqual(self.open_page("another-run-7")[0][:len(told)], told)

        self.request("POST", "/hangup", {})           # it can still be judged
        self.assertEqual(self.open_page()[0][-1]["event"]["kind"], "call_end")
        self.request("POST", "/reviewed", {})
        self.assertEqual(self.open_page()[0], [])

    def test_a_study_is_told_while_it_runs_and_not_after(self):
        del self.screen.publish
        told = []

        def study(model, skills_dir, tell):
            tell("Looking again")
            told.extend(self.open_page()[0])
            raise models.ModelError("too busy")
        with mock.patch.object(shadow, "study", study):
            self.request("POST", "/study", {})
            self.wait_for(lambda: told and not self.screen.busy.locked())
        self.assertEqual([e["kind"] for e in told], ["studying", "looking_again"])
        self.assertEqual(self.open_page()[0], [])

    def test_when_a_colleague_takes_the_call_rookie_leaves_the_line(self):
        self.request("POST", "/call", {"phone": "050-000-0001"})
        self.request("POST", "/say", {"text": "It's 9999."})        # the wrong ID
        self.assertIn("a colleague will take it from here", self.said("rookie")[-1])
        self.assertEqual((self.steps()[-1]["kind"], self.steps()[-1]["handed_over"]), ("call_end", True))
        self.assertIsNone(self.screen.call)
        self.assertEqual(self.request("POST", "/say", {"text": "Hello?"})[0], 400)
        self.assertIsNotNone(self.screen.finished)    # its trainer can still judge the call

    def at_work(self):
        """A caller says something, and Rookie is in the middle of its answer until `go_on` is set."""
        at_work, go_on, step = threading.Event(), threading.Event(), self.screen.call.chat.step

        def slowly():
            at_work.set()
            go_on.wait(20)
            return step()
        self.screen.call.chat.step = slowly
        talk = threading.Thread(target=self.request, args=("POST", "/say", {"text": "It's 5561. Why did I pay more?"}))
        talk.start()
        self.assertTrue(at_work.wait(20))
        self.addCleanup(talk.join)
        self.addCleanup(go_on.set)
        return go_on

    def test_the_caller_can_hang_up_at_any_moment(self):
        self.request("POST", "/call", {"phone": "050-000-0003"})
        go_on, answers = self.at_work(), []
        call = self.screen.call
        leave = threading.Thread(target=lambda: answers.append(self.request("POST", "/hangup", {})[0]))
        leave.start()
        self.wait_for(lambda: call.gone)
        go_on.set()
        leave.join(20)
        self.assertEqual(answers, [200])
        self.assertEqual(self.steps()[-1]["kind"], "call_end")
        self.assertEqual(self.said("rookie"), [GREETING["en"]])     # nobody was there to hear more
        self.assertFalse(call.account.actions)

    def test_what_rookie_says_after_that_is_not_heard(self):
        self.request("POST", "/call", {"phone": "050-000-0003"})
        self.screen.speak = heard = mock.Mock()

        def late():
            self.screen.caller_left()
            return models.Reply("Are you still there?", model="stand-in")
        self.screen.call.chat.step = late
        self.request("POST", "/say", {"text": "Bye."})
        self.assertIn("Are you still there?", self.said("rookie"))
        heard.assert_not_called()

    def test_who_hangs_up_does_not_wait_for_a_yes(self):
        for skill in gate.Policy().skills():
            gate.Ledger(gate.Policy(), "stand-in").set(skill, "ask_first")
        self.request("POST", "/call", {"phone": "050-000-0003"})
        self.screen.call.hear("Money is tight, I can't pay all of this.")
        talk = threading.Thread(target=self.request, args=("POST", "/say", {"text": "5561"}))
        talk.start()
        self.wait_for(lambda: self.seen[-1]["kind"] == "approval")
        self.assertEqual(self.request("POST", "/hangup", {})[0], 200)
        talk.join(20)
        self.assertEqual([e["allow"] for e in self.seen if e["kind"] == "approval_done"], [False])
        self.assertFalse(self.screen.finished.account.actions)

    def test_a_new_level_counts_for_the_call_on_the_line(self):
        self.request("POST", "/call", {"phone": "050-000-0003"})
        self.request("POST", "/level", {"skill": "payments", "level": "alone"})
        for line in ("Money is tight, I can't pay all of this.", "5561"):
            self.request("POST", "/say", {"text": line})
        self.assertEqual([action[0] for action in self.screen.call.account.actions], ["payment_link"])

    def test_a_right_can_be_taken_away_while_rookie_is_thinking(self):
        thinking, go_on, step = threading.Event(), threading.Event(), standin._StandInChat.step

        def slowly(chat):
            thinking.set()
            go_on.wait(30)
            return step(chat)

        self.request("POST", "/level", {"skill": "payments", "level": "alone"})
        self.request("POST", "/call", {"phone": "050-000-0003"})
        self.request("POST", "/say", {"text": "Money is tight, I can't pay all of this."})
        with mock.patch.object(standin._StandInChat, "step", slowly):
            said = threading.Thread(target=self.request, args=("POST", "/say", {"text": "5561"}))
            said.start()
            thinking.wait(30)
            answer = self.request("POST", "/level", {"skill": "payments", "level": "watch"})
            go_on.set()
            said.join()
        self.assertEqual(answer[0], 200, answer)
        self.assertEqual((self.screen.call or self.screen.finished).account.actions, [])
        self.assertEqual(self.request("POST", "/level", {"skill": "payments", "level": "boss"})[0], 400)

    def test_a_call_is_judged_once(self):
        judged = {"chosen": ["stay_discount"], "reason": "extra_data", "note": "Too little."}
        self.assertEqual(self.request("POST", "/review", judged)[0], 400)            # there was no call yet
        self.request("POST", "/call", {"phone": "050-000-0003"})
        self.request("POST", "/hangup", {})
        status, answer = self.request("POST", "/review", judged)
        self.assertEqual((status, b"Nobody said anything" in answer), (400, True))
        self.request("POST", "/call", {"phone": "050-000-0003"})
        self.request("POST", "/say", {"text": "Why did I pay more this month?"})
        self.request("POST", "/hangup", {})
        self.assertEqual([self.request("POST", "/review", judged)[0] for _ in range(2)], [200, 400])

    def test_whatever_is_sent_gets_an_answer(self):
        self.request("POST", "/call", {"phone": "050-000-0001"})
        json_ = {"Content-Type": "application/json"}
        for path, body, headers in (
                ("/say", b"{", json_), ("/say", b"[]", json_), ("/approval", b"[1]", json_), ("/say", b"\xff", json_),
                ("/say", b"[" * 100_000, json_), ("/say", {"text": ["a"]}, {}), ("/say", {"text": " "}, {}),
                ("/say", {"text": "a" * 2001}, {}), ("/call", {"phone": {}}, {}), ("/review", {"chosen": 7}, {}),
                ("/level", {"skill": ["identity"], "level": "alone"}, {}), ("/answer", {"choice": "calls"}, {}),
                ("/ring", {}, {}), ("/nothing", {}, {})):
            status, answer = self.request("POST", path, body, **headers)
            self.assertEqual(status, 400, (path, body))
            self.assertNotIn(str(config.state_dir()), json.loads(answer)["error"])
        self.assertEqual(self.said("caller"), [])
        self.assertEqual(self.request("POST", "/say", {"text": "Half a letter: \ud83d"})[0], 200)
        self.assertEqual(self.said("caller"), ["Half a letter: ?"])

        for length in ("-1", "abc", "9" * 5000):
            with socket.create_connection(self.server.server_address, timeout=10) as page:
                page.sendall(f"POST /say HTTP/1.1\r\nHost: 127.0.0.1:{self.server.server_port}\r\n"
                             f"Content-Type: application/json\r\nContent-Length: {length}\r\n\r\n".encode())
                self.assertIn(b" 400 ", page.recv(100))

    def test_a_damaged_file_is_said_on_the_page(self):
        (config.state_dir() / "findings.json").write_text("{", encoding="utf-8")
        status, answer = self.request("GET", "/state")
        self.assertEqual(status, 500)
        self.assertIn("findings.json is damaged", json.loads(answer)["error"])

    def test_a_long_day_does_not_fill_the_memory_with_sounds(self):
        with mock.patch.multiple(voice, voices=lambda text="": ["kokoro"], speak=lambda text: (b"sound", "audio/wav")):
            urls = [self.screen.sound("Hello.") for _ in range(60)]
        self.assertEqual(len(self.screen.sounds), server.KEPT_SOUNDS)
        self.assertEqual([self.request("GET", url)[0] for url in (urls[0], urls[-1])], [404, 200])


class TrainingACopy(Client, RepoTest):
    """`train`: a reviewer's own Rookie, with no git and nothing changed in the repo."""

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
        self.post("/reject", why="Say that it is free.")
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

    def test_a_repair_never_overwrites_what_was_learned_after_its_tests(self):
        self.post("/study")
        self.post("/call", phone="050-000-0008")
        for line in ("Why did my bill go up?", "6318", "Can you cancel it?"):
            self.post("/say", text=line)
        self.post("/hangup")
        self.assertEqual(self.post("/review", chosen=["waive_late_fee"], reason="late_fee")["problems"],
                         ["missing waive_late_fee"])
        self.post("/fix")
        self.post("/answer", choice="own", text="Only once every 12 months, and only after five years.")
        rules = self.copy / "skills" / "late-fees.md"
        self.assertIn("only after five years. [trainer", rules.read_text("utf-8"))
        self.assertIn("have changed since this repair was tested", self.post("/approve")["error"])
        self.assertIn("only after five years. [trainer", rules.read_text("utf-8"))
        self.assertIsNone(self.screen.state()["waiting"])
        self.assertIsNotNone(self.screen.state()["mistake"])        # so that it can be repaired again

    def test_a_yes_settles_only_the_mistake_it_is_about(self):
        self.bad_call()
        self.post("/fix")
        self.assertIn("still waiting", self.post("/fix")["error"])
        self.post("/call", phone="050-000-0001")      # another mistake, while the first repair waits
        for line in ("What is this extra charge?", "3815", "Bye."):
            self.post("/say", text=line)
        self.post("/hangup")
        self.post("/review", chosen=["waive_late_fee"], reason="late_fee")
        ledger = gate.Ledger(gate.Policy(), "stand-in")
        ledger.record("data-usage", True, call="C1")
        ledger.save()
        self.post("/approve")
        self.assertEqual(self.screen.state()["mistake"]["problems"], ["missing waive_late_fee"])
        self.assertEqual(gate.Ledger(gate.Policy(), "stand-in").data["data-usage"]["streak"], 0)      # new rules

    def test_a_page_that_opens_after_a_repair_shows_how_it_went(self):
        self.bad_call()
        del self.screen.publish
        self.screen.publish("fix", step="thinking", attempt=1)      # from before: a repair of another mistake
        told, publish = [], self.screen.publish

        def seen_too(kind, **data):
            publish(kind, **data)
            told.append(dict(data, kind=kind))
        self.screen.publish = seen_too
        self.screen.forget("repair")
        for path in ("/fix", "/approve"):
            told.clear()
            self.request("POST", path, {})
            self.wait_for(lambda: told and told[-1]["kind"] == "done")
        steps = [e.get("step", e["kind"]) for e in self.open_page()[0] if e["kind"] in ("mistake", "fix")]
        self.assertEqual((steps[:2], steps[-2:]), (["mistake", "thinking"], ["published", "approved"]))
        self.request("POST", "/call", {"phone": "050-000-0003"})    # the next call: that story is over
        self.assertEqual({e["kind"] for e in self.open_page()[0]}, {"trace"})

    def test_a_repair_that_breaks_off_says_so(self):
        self.bad_call()
        with mock.patch.object(fix, "repair", side_effect=models.ModelError("too busy")):
            self.assertEqual(self.post("/fix")["error"], "too busy")
        self.assertEqual([e["step"] for e in self.seen if e["kind"] == "fix"], ["stopped"])
