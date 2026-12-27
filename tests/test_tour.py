"""The recorded first day: that it is complete, that it is the real one, and that it can stand on its own."""
import contextlib
import http.client
import io
import json
import re
import threading
import unittest
from pathlib import Path

from rookie import __main__ as command, config
from rookie.screen import pages, server

from .helpers import RepoTest

SCREEN = config.ROOT / "rookie" / "screen"
DAY = json.loads((pages.FIRST_DAY / "day.json").read_text(encoding="utf-8"))
STORY = (SCREEN / "story.js").read_text(encoding="utf-8")


def final_state() -> dict:
    state = dict(DAY["start"])
    for moment in DAY["moments"]:
        state.update(moment.get("state", {}))
    return state


class Recording(unittest.TestCase):
    def test_every_sentence_of_the_story_has_a_voice_and_no_voice_is_left_over(self):
        told = {json.loads(f'"{text}"') for text in re.findall(r'say\("((?:[^"\\]|\\.)*)"', STORY)}
        events = [moment["event"] for moment in DAY["moments"] if "event" in moment]
        heard = {event["event"].get("text") for event in events if event["kind"] == "trace"}
        asked = {event["text"] for event in events if event["kind"] in ("question", "interview_done")}
        self.assertGreater(len(told), 25)
        self.assertEqual(told - set(DAY["voices"]), set())
        self.assertEqual(set(DAY["voices"]) - told - heard - asked, set())

    def test_every_voice_is_there_and_was_measured(self):
        files = {voice["file"] for voice in DAY["voices"].values()}
        self.assertEqual(files, {f"voice/{path.name}" for path in (pages.FIRST_DAY / "voice").iterdir()})
        for text, voice in DAY["voices"].items():
            self.assertRegex(voice["shape"], r"^\d+$")
            self.assertAlmostEqual(len(voice["shape"]) / 15, voice["seconds"], delta=0.1, msg=text)

    def test_time_only_goes_forward(self):
        times = [moment["t"] for moment in DAY["moments"]]
        self.assertEqual(times, sorted(times))

    def test_each_chapter_starts_at_something_that_was_done_that_day(self):
        done = [moment["post"] for moment in DAY["moments"] if "post" in moment]
        starts = re.findall(r'starts: \["(/\w+)", (\d)\]', STORY)
        self.assertEqual(len(starts), 6)                      # the seventh starts when everything has happened
        for path, number in starts:
            self.assertGreater(done.count(path), int(number))

    def test_it_ends_where_the_story_says(self):
        """What Rookie says out loud is what the recording holds."""
        state = final_state()
        self.assertIsNone(state["mistake"])
        rules = [rule for skill in state["skills"] for rule in skill["rules"]]
        self.assertTrue(any("five or more years" in rule["text"] for rule in rules))
        self.assertFalse(any("12 months" in rule["text"] and "waiver" in rule["text"] for rule in rules))
        readme = (config.ROOT / "README.md").read_text(encoding="utf-8")
        measured = re.findall(r"(?:handbook only|recorded calls|trainer's answers): (\d+), (one|three|five)", readme)
        taught = {"one": 1, "three": 3, "five": 5}
        self.assertEqual([(stage["passed"], stage["taught"]) for stage in state["scores"]["stages"]],
                         [(int(right), taught[of_six]) for right, of_six in measured], "not the numbers in the README")
        approved = next(m["event"] for m in DAY["moments"] if m.get("event", {}).get("step") == "approved")
        self.assertTrue(approved["waited"].startswith("79"), approved["waited"])

    def test_nothing_on_the_page_can_become_markup(self):
        """What a model or a caller says goes in as text. Only Rookie's face is markup, and that is a constant."""
        for path in SCREEN.glob("*.js"):
            code = path.read_text(encoding="utf-8")
            markup = re.findall(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", code)
            self.assertEqual(markup, ["innerHTML"] if path.name == "rookie.js" else [], path.name)


class Served(RepoTest):
    def start(self, page) -> int:
        threading.Thread(target=page.serve_forever, daemon=True).start()
        self.addCleanup(page.server_close)
        self.addCleanup(page.shutdown)
        return page.server_port

    def get(self, port, path):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        connection.request("GET", path)
        answer = connection.getresponse()
        return answer.status, answer.getheader("Content-Type"), answer.read()

    def test_the_tour_needs_no_key_and_only_sends_files(self):
        port = self.start(pages.make_tour(0))
        status, kind, page = self.get(port, "/")
        self.assertEqual((status, kind), (200, "text/html; charset=utf-8"))
        self.assertIn(b'data-mode="tour">', page)
        self.assertEqual(self.get(port, "/day/day.json")[:2], (200, "application/json"))
        voice = next(iter(DAY["voices"].values()))["file"]
        self.assertEqual(self.get(port, f"/day/{voice}")[:2], (200, "audio/mpeg"))
        for path in ("/server.py", "/../README.md", "/day/../../README.md", "/.env", "/state"):
            self.assertEqual(self.get(port, path)[0], 404, path)

    def test_a_live_page_can_show_the_recorded_day_too(self):
        port = self.start(server.make_server("standin", None, 0))
        self.assertIn(b'data-mode="live">', self.get(port, "/")[2])
        self.assertIn(b'data-mode="tour" data-live="yes">', self.get(port, "/tour")[2])
        self.assertEqual(self.get(port, "/day/day.json")[0], 200)

    def test_it_can_be_saved_as_a_website(self):
        folder = Path(self.folder()) / "site"
        with contextlib.redirect_stdout(io.StringIO()):
            command.main(["tour", "--save", str(folder), "--address", "https://example.com/rookie"])
        page = (folder / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-mode="tour"', page)
        self.assertIn('content="https://example.com/rookie/social.png"', page)
        for name in re.findall(r'(?:src|href)="([\w./-]+\.\w+)"', page):
            self.assertTrue((folder / name).exists(), name)
        self.assertTrue((folder / "day" / "day.json").exists())
        self.assertFalse(list(folder.rglob("*.py")))
        with self.assertRaises(config.Trouble):               # it never mixes with files that are already there
            pages.save(folder)


if __name__ == "__main__":
    unittest.main()
