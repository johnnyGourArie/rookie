"""What Rookie keeps on disk: a crash, a damaged file, a wrong setting. Nothing is lost or guessed without a word."""
import json
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from rookie import ask, config, gate, home_voice, memory, pulls, scenarios, shadow, skills, trace
from rookie.config import Trouble, read_json, state_dir, write_json
from rookie.fix import saved_mistake
from rookie.standin import StandInModel

from .helpers import RepoTest


class Stored(RepoTest):
    def test_a_crash_while_writing_leaves_the_old_file_whole(self):
        path = state_dir() / "levels.json"
        write_json(path, {"credits": 1})
        out = mock.patch.object(config.os, "replace", side_effect=OSError("the power went out"))
        with out, self.assertRaises(OSError):
            write_json(path, {"credits": 2})
        self.assertEqual(read_json(path, dict), {"credits": 1})
        self.assertEqual([file.name for file in state_dir().iterdir()], ["levels.json"])       # and no half file

    def test_windows_may_need_a_second_try(self):
        path, real, tries = state_dir() / "levels.json", os.replace, []

        def busy(new, old):
            tries.append(old)
            if len(tries) < 3:
                raise PermissionError("somebody is reading it")
            real(new, old)
        with mock.patch.object(config.os, "replace", busy), mock.patch.object(config.time, "sleep"):
            write_json(path, {"credits": 1})
        self.assertEqual((len(tries), read_json(path, dict)), (3, {"credits": 1}))

    def test_a_damaged_file_is_named(self):
        readers = {"levels.json": lambda: gate.Ledger(gate.Policy()), "answers.json": ask.load,
                   "findings.json": shadow.load, "corrections.json": scenarios.decisions,
                   "mistake.json": lambda: saved_mistake(self.root), "pr/R001.json": pulls.pending}
        (state_dir() / "pr").mkdir()
        for name, read in readers.items():
            for text in ("", '{"half": ', "null", "7", "\ufffd\x00"):
                path = state_dir() / name
                path.write_text(text, encoding="utf-8")
                with self.subTest(file=name, text=text), self.assertRaises(Trouble) as told:
                    read()
                self.assertIn(str(path), str(told.exception))
                path.unlink()
            read()                                                  # without the file it just starts again

    def test_a_change_in_any_file_behind_a_call_counts(self):
        """Then no old test result holds. A new file is easily forgotten. promises.py is for live calls only."""
        counts, behind = {path.stem for path in memory.CODE}, set()
        for name in ("loop", "answers"):
            text = Path(memory.__file__).with_name(f"{name}.py").read_text(encoding="utf-8")
            behind |= {name, *(a or b for a, b in re.findall(r"^from \.(?:(\w+) import| import (\w+))", text, re.M))}
        self.assertEqual(behind - counts, {"config", "promises"})

    def test_a_damaged_memory_only_means_that_calls_run_again(self):
        call = scenarios.suite("visible")[0]
        for text in ("", "[]", "null", '{"half": '):
            (state_dir() / "results-cache.json").write_text(text, encoding="utf-8")
            self.assertIsNone(memory.Memory(self.settings).known(call, config.SKILLS_DIR))

    def test_what_it_knew_before_a_new_study_is_kept(self):
        skills.add_rule(self.root / "skills", "credits", "A rule that is not in git", "trainer")
        shadow.study(StandInModel(), self.root / "skills")
        self.assertNotIn("A rule that is not in git", (self.root / "skills" / "credits.md").read_text(encoding="utf-8"))
        self.assertIn("A rule that is not in git", (shadow.before() / "credits.md").read_text(encoding="utf-8"))

    def test_a_log_with_every_kind_of_line_break_can_be_read_again(self):
        said = "one\u2028two\x85three\x0bfour\rfive\nsix"
        log = trace.Trace(state_dir() / "call.jsonl")
        log.log("caller", text=said)
        self.assertEqual([event["text"] for event in trace.read(log.path)], [said])


class RuleFiles(unittest.TestCase):
    HEAD = "---\nname: credits\ndescription: Money back\n---\n"

    def test_a_line_without_a_source_is_not_left_out_silently(self):
        for line in ("- Give ₪30 to everyone.", "Give ₪30 to everyone. [trainer]", "-  [trainer]"):
            with self.subTest(line), self.assertRaisesRegex(Trouble, "credits.md has a line that is not a rule"):
                skills.parse(f"{self.HEAD}- A rule. [H-1.1]\n{line}\n", "skills/credits.md")

    def test_a_file_without_its_name_is_named(self):
        for text in ("", "- A rule. [H-1.1]\n", "---\nname: credits\n---\n- A rule. [H-1.1]\n"):
            with self.subTest(text), self.assertRaisesRegex(Trouble, "credits.md has to start with a name"):
                skills.parse(text, "skills/credits.md")

    def test_an_empty_rule_is_never_written(self):
        folder = state_dir() / "rules"
        skills.copy_folder(config.DAY_ONE_DIR, folder)
        skills.add_rule(folder, "credits", " \n ", "trainer")
        self.assertEqual(len(skills.load_all(folder)["credits"].rules), 1)
        self.assertNotIn("trainer", (folder / "credits.md").read_text(encoding="utf-8"))


class HebrewWords(unittest.TestCase):
    def test_every_word_can_end_the_way_it_is_written(self):
        """Five letters look different at the end of a word. "תמתיני?" was meant for "please wait" to a woman or a man,
        but to a man it is "תמתין", so the list never found that. Six words in the lists were like this."""
        for path in Path(config.__file__).parent.glob("*.py"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                line = re.sub(r"\[[^\]]*\]", "א", line)                     # one of these letters
                for wrong in (r"[כמנפצ](?:[א-ת]\?)*(?![א-ת(?]|\\w)", r"[ךםןףץ](?=[א-ת])"):
                    self.assertNotRegex(line, wrong, f"{path.name}:{number}")


class WhoeverRunsTheTests(unittest.TestCase):
    def test_nothing_of_theirs_is_used(self):
        """A key in .env would cost them money here. Other rules, or one repaired mistake, would turn a test red."""
        for place in (config.DOTENV, config.SKILLS_DIR, config.state_dir(), scenarios.REGRESSIONS, home_voice.FOLDER):
            self.assertNotIn(config.ROOT, place.parents)
        self.assertEqual([name for name in os.environ if name.endswith("_API_KEY") or name.startswith("ROOKIE_")],
                         ["ROOKIE_STATE"])


class TheReadme(unittest.TestCase):
    def test_it_knows_how_long_the_loop_is_and_names_every_file(self):
        readme = (config.ROOT / "README.md").read_text(encoding="utf-8")
        loop = (config.ROOT / "rookie/loop.py").read_text(encoding="utf-8")
        self.assertIn(f"(rookie/loop.py), {len(loop.splitlines())} lines:", readme)
        files = readme.split("| File | What it does |")[1]
        for path in (config.ROOT / "rookie").glob("[a-z]*.py"):
            self.assertIn(path.name, files)


class OnGitHub(unittest.TestCase):
    def test_a_step_on_windows_stops_at_the_first_error(self):
        """Its own shell goes on, and only the last command counts. So "the packages install" was green for days, and
        they did not install."""
        for path in (config.ROOT / ".github/workflows").glob("*.yml"):
            text = path.read_text(encoding="utf-8")
            if "windows" in text:
                self.assertIn("        shell: bash", text, path.name)


class FromTheSettings(unittest.TestCase):
    def test_a_number_that_is_none_is_refused_and_named(self):
        for name, wrong in (("ROOKIE_MAX_COST", ("abc", "0,50", "nan", "inf", "-1")),
                            ("ROOKIE_MAX_RUN_COST", ("ten", "nan", "-0.1")),
                            ("ROOKIE_WORKERS", ("many", "0", "2.5", "-3"))):
            for text in wrong:
                refused = self.assertRaisesRegex(Trouble, f"{name} is set to {text}")
                with self.subTest(f"{name}={text}"), mock.patch.dict(os.environ, {name: text}), refused:
                    config.load("standin")
        with mock.patch.dict(os.environ, ROOKIE_MAX_COST="0.25", ROOKIE_WORKERS="2", ROOKIE_MAX_RUN_COST=""):
            settings = config.load("standin")
        self.assertEqual((settings.max_cost, settings.workers, settings.max_run_cost), (0.25, 2, 10))

    def test_an_env_file_as_windows_writes_it(self):
        text = "# my keys\r\nROOKIE_TEST_KEY='abc=1' # the first\r\nROOKIE_TEST_EMPTY=\r\n"
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            path = state_dir() / "env.txt"
            path.write_bytes(text.encode(encoding))
            with self.subTest(encoding), mock.patch.dict(os.environ):
                config.load_dotenv(path)
                self.assertEqual(os.environ.get("ROOKIE_TEST_KEY"), "abc=1")
                self.assertNotIn("ROOKIE_TEST_EMPTY", os.environ)

    def test_an_env_file_that_is_no_text_is_named(self):
        path = state_dir() / "env.bin"
        path.write_bytes(b"\x93\xff\xfe KEY=1")
        with self.assertRaisesRegex(Trouble, "env.bin is not a plain text file"):
            config.load_dotenv(path)

    def test_a_folder_where_it_may_not_write_is_named(self):
        blocked = state_dir() / "a-file"
        blocked.write_text(json.dumps({}), encoding="utf-8")
        refused = self.assertRaisesRegex(Trouble, "ROOKIE_STATE can name another folder")
        with mock.patch.dict(os.environ, ROOKIE_STATE=str(blocked / "state")), refused:
            state_dir()


if __name__ == "__main__":
    unittest.main()
