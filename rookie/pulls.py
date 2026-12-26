"""Puts a repair on a branch of its own, as a GitHub pull request if you like, and
merges it only when a person says yes.

The yes is not enough by itself: rookie/guard.py checks what the change touches,
and with a pull request the tests on GitHub have to pass first. One fix waits at a
time, because each one records the model's answers to the old mistakes again.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from . import guard, words
from .config import COMMAND, ROOT, read_json, state_dir, write_json
from .fix import Case, FixError, Repair, not_this, settle, test_file
from .scenarios import left_out

AUTHOR = "Rookie <rookie@localhost>"
# What Rookie itself writes in the repo: its rules, and the tests and saved answers of its repairs.
ITS_OWN = ("skills", "tests/regressions", "tests/saved_answers.jsonl")
TESTS = "test"      # the job in .github/workflows/test.yml. Other checks alone don't count as "the tests passed"
SAID_NO = {"tests": "The tests said no", "trainer": "The trainer said no", "guard": "Refused before testing"}
FINE = ("success", "neutral", "skipped")
GROUPS = {"visible test calls": "practice calls", "hidden test calls": "hidden calls"}
PAUSE, STARTS_WITHIN, ENDS_WITHIN = 4, 90, 900      # seconds, waiting for the tests on GitHub
AT_MOST = 300                                       # seconds for one git or gh command
NO_QUESTIONS = {"GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}     # nobody would see them ask for a password


# ------------------------------------------------------------- git and GitHub

def _run(command: list, cwd: Path) -> str:
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, timeout=AT_MOST, env={**os.environ, **NO_QUESTIONS})
    except FileNotFoundError:
        raise FixError(f"{command[0]} is not installed.") from None
    except subprocess.TimeoutExpired:
        raise FixError(f"{' '.join(command[:3])} did not end within {AT_MOST // 60} minutes.") from None
    if done.returncode:
        said = " ".join((done.stderr.strip() or done.stdout).split())
        raise FixError(f"{' '.join(command[:3])} failed: {said}")
    return done.stdout.strip()


def _git(root: Path, *args) -> str:
    return _run(["git", *args], root)


def _github(root: Path, path: str = "", method: str = "GET", **fields) -> dict:
    """GitHub's REST API, through the gh command, which already knows who you are."""
    command = ["gh", "api", f"repos/{{owner}}/{{repo}}/{path}".rstrip("/"), "--method", method]
    for name, value in fields.items():
        command += ["--raw-field", f"{name}={value}"]
    return json.loads(_run(command, root))


def identity(root: Path) -> list:
    """Git needs a committer. Use the machine's, or Rookie's if it has none."""
    done = subprocess.run(["git", "config", "user.email"], cwd=root, capture_output=True)
    return [] if done.stdout.strip() else ["-c", "user.name=Rookie", "-c", "user.email=rookie@localhost"]


def learned(root: Path = ROOT) -> bool:
    """Is there something new in skills/ that is not committed yet?"""
    try:
        return bool(_git(root, "status", "--porcelain", "--", "skills"))
    except FixError:
        return False


def commit_learning(root: Path = ROOT) -> None:
    """Only what Rookie wrote. Whatever else you are working on stays as it is."""
    paths = [path for path in ITS_OWN if (root / path).exists() or _git(root, "ls-files", "--", path)]
    _git(root, "add", "-A", "--", *paths)
    _git(root, *identity(root), "commit", "-q", "-m", "Rookie learns from the calls and the trainer", "--", *paths)


def check_ready(root: Path = ROOT, pr: bool = False) -> None:
    """Checked before a repair starts, so no money goes into a fix that cannot be kept."""
    try:
        _git(root, "rev-parse", "--verify", "HEAD")
    except FixError:
        raise FixError("Fixes are git branches, so this needs a git repository with a commit.") from None
    if _git(root, "status", "--porcelain", "--", *ITS_OWN):
        raise FixError("There are changes that are not committed yet. Do that first:  "
                       "git add skills tests && git commit -m 'What Rookie knows now'")
    if pending():
        raise FixError(f"{pending()[-1]['id']} is still waiting for your answer: "
                       f"{COMMAND} approve, or reject.")
    if pr:
        check_github(root)


def check_github(root: Path = ROOT) -> None:
    if not shutil.which("gh"):
        raise FixError("A pull request needs the GitHub CLI: https://cli.github.com")
    base = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    try:
        ahead = _git(root, "rev-list", "--count", f"origin/{base}..{base}")
    except FixError:
        raise FixError(f"Put the repository on GitHub first:  git push -u origin {base}") from None
    if ahead != "0":
        raise FixError(f"Push {base} first (git push), so the pull request shows only the fix.")
    if not _github(root).get("permissions", {}).get("push"):
        raise FixError("The GitHub CLI may not write to this repository. Try:  gh auth login")
    try:
        _git(root, "push", "-q", "--dry-run", "origin", base)          # git has its own way to sign in
    except FixError as error:
        raise FixError(f"The GitHub CLI may write to this repository, but git may not ({error}). Try:  "
                       "gh auth setup-git") from None


# ------------------------------------------------------------- the proposal

def scores(check) -> list[list[str]]:
    """The test calls that went right, before and after the change."""
    rows = [["the failed call", "no" if check.reproduced else "yes on replay", "yes"]]
    for group, (passed, total) in check.after.items():
        rows.append([GROUPS.get(group, group), f"{check.before[group][0]}/{total}", f"{passed}/{total}"])
    return rows


def ran_again(check) -> str:
    told = [f"With the change, {check.ran} of the {sum(n for _, n in check.after.values())} test calls "
            "were run again. The others never opened this skill, so nothing changed for them."]
    if check.again:
        told.append(f"{check.again} of them went wrong at first and had a second try. Before the change, "
                    "every call had one.")
    return " ".join([*told, *filter(None, [left_out()])])


def harmless(text: str) -> str:
    """On GitHub "@dana" calls somebody and "fixes #1" closes something. What a model or a caller says must do
    neither, so a sign that nobody sees comes in between. It is one line, so it can't end the box it stands in."""
    return re.sub(r"[@#<]|(?i:GH-)|:(?=//)", "\\g<0>\u2060", " ".join(text.split()))


def text(result: Repair) -> str:
    """The body of a pull request: everything a trainer needs to decide."""
    case, check = result.case, result.check
    lines = [f"**What went wrong** ({case.origin})", ""]
    lines += [f"- {words.problem(problem)}" for problem in case.problems]
    if case.note:
        lines += ["", f"Trainer's note: {harmless(case.note)}"]
    if case.changed_mind:
        lines += ["", f"The trainer's answer to Rookie's question was: “{words.SIDES['handbook']}” What they say last "
                      "counts, so the test calls follow it too."]
    if case.tried:
        lines += ["", "**Tried before**", ""]
        lines += [f"{number}. {SAID_NO[tried['by']]}: {harmless(words.plainly(tried['why'])) or 'no reason given'}"
                  for number, tried in enumerate(case.tried, 1)]
    lines += ["", f"**The change**, in `skills/{result.proposal['skill']}.md` only", "", "```diff"]
    lines += [f"-{r.line()[1:]}" for r in result.removed] + [f"+{r.line()[1:]}" for r in result.added]
    lines += ["```", "", "Rookie wrote every added line itself, so check that each one is what you want.", "",
              harmless(words.plainly(result.proposal["why"])), "", "**Test calls that went right**", "",
              "| | before | after |", "|---|---|---|", *(f"| {' | '.join(row)} |" for row in scores(check)),
              "", ran_again(check), "", "**The call**", "", "```", *spoken(case), "```", "",
              f"Model: {result.model}. Proposed and tested in {result.seconds:.0f}s, "
              f"attempt {result.attempts}."]
    return "\n".join(lines) + "\n"


def spoken(case: Case) -> list[str]:
    return [harmless(line) for line in case.transcript if not line.startswith("(")]


def publish(result: Repair, root: Path = ROOT, open_pr: bool = False) -> dict:
    """Commit the change on its own branch; push it and open a pull request if asked.

    If GitHub can't be reached, the repair still waits for its answer here, and `problem` says what to do.
    """
    case, skill, rid = result.case, result.proposal["skill"], result.case.scenario.id
    base = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    branch = f"rookie/fix-{rid}"
    if _git(root, "branch", "--list", branch):
        branch += f"-{int(time.time())}"
    title = f"Rookie fixes mistake {rid} in {skill}"
    tree, done = result.work / "tree", False
    _git(root, "worktree", "add", "-q", "-b", branch, str(tree), "HEAD")
    try:
        shutil.copy(result.work / "skills" / f"{skill}.md", tree / "skills" / f"{skill}.md")
        tests = tree / "tests" / "regressions"
        tests.mkdir(parents=True, exist_ok=True)
        (tests / f"{rid}.json").write_text(test_file(result), encoding="utf-8")
        shutil.copy(result.work / "answers.jsonl", tree / "tests" / "saved_answers.jsonl")
        _git(tree, "add", "skills", "tests")
        _git(tree, *identity(tree), "commit", "-q", "--author", AUTHOR,
             "-m", f"{title}\n\n{harmless(result.proposal['why'])}")
        _refuse(guard.check(base, branch, root))
        done = True
    finally:
        _git(root, "worktree", "remove", "--force", str(tree))
        if not done:
            _git(root, "branch", "-q", "-D", branch)

    folder = state_dir() / "pr"
    folder.mkdir(exist_ok=True)
    (folder / f"{rid}.md").write_text(text(result), encoding="utf-8")
    record = {"id": rid, "title": title, "branch": branch, "base": base, "skill": skill,
              "change": result.change(), "url": None, "number": None,
              "failed_at": case.failed_at, "proposed_at": time.time(), "approved_at": None,
              "rejected_at": None}
    _save(record)
    if open_pr:
        try:
            put_on_github(record, root)
        except FixError as error:       # hours of test calls may be behind it, so it is not thrown away
            record["problem"] = (f"The repair is ready, but it did not get to GitHub ({error}). You can answer it "
                                 f"here, or try GitHub again:  {COMMAND} fix --pr")
    return record


def put_on_github(record: dict, root: Path = ROOT) -> dict:
    """Push the branch and open the pull request. Can be done again if it stopped halfway."""
    _git(root, "push", "-q", "-u", "origin", record["branch"])
    there = _github(root, f"pulls?state=open&head={{owner}}:{record['branch']}")
    pull = there[0] if there else _github(root, "pulls", "POST", title=record["title"], head=record["branch"],
                                          base=record["base"], body=body(record))
    record.update(url=pull["html_url"], number=pull["number"])
    _save(record)
    return record


def body(record: dict) -> str:
    return (state_dir() / "pr" / f"{record['id']}.md").read_text(encoding="utf-8")


# ------------------------------------------------------------- the answer

def _save(record: dict) -> None:
    write_json(state_dir() / "pr" / f"{record['id']}.json", record)


def _refuse(problems: list) -> None:
    if problems:
        raise FixError("Not merging, the change touches more than it may: " + "; ".join(problems))


def pending() -> list[dict]:
    found = [read_json(path, dict) for path in (state_dir() / "pr").glob("R*.json")]
    return sorted((r for r in found if not r["approved_at"] and not r["rejected_at"]),
                  key=lambda r: r["proposed_at"])


def _waiting(rid: str | None) -> dict:
    found = [r for r in pending() if rid in (None, r["id"])]
    if not found:
        raise FixError("No fix is waiting for your answer.")
    return found[-1]


def approve(rid: str | None = None, root: Path = ROOT,
            progress=lambda kind, **data: None) -> dict:
    """The trainer's yes: merge the branch, on GitHub if there is a pull request."""
    record = _waiting(rid)
    current = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if current != record["base"]:
        raise FixError(f"Switch to {record['base']} first (you are on {current}).")
    if record["number"]:
        approved_at = _merge_on_github(record, root, progress)
    else:
        _refuse(guard.check("HEAD", record["branch"], root))
        try:
            _git(root, *identity(root), "merge", "-q", "--no-ff", "-m", f"Approve fix {record['id']}",
                 record["branch"])
        except FixError:
            subprocess.run(["git", "merge", "--abort"], cwd=root, capture_output=True)
            raise
        approved_at = time.time()
    record["approved_at"] = approved_at
    _save(record)
    settle(record["skill"], record["failed_at"])
    _remove_branch(record, root)
    return record


def _remove_branch(record: dict, root: Path) -> None:
    """It has its answer. On GitHub the pull request still shows every line."""
    if _git(root, "branch", "--list", record["branch"]):
        _git(root, "branch", "-q", "-D", record["branch"])
    if record["number"]:
        with contextlib.suppress(FixError):         # GitHub may have removed it already
            _git(root, "push", "-q", "origin", "--delete", record["branch"])


def _merge_on_github(record: dict, root: Path, progress) -> float:
    """Returns when it was merged, which is earlier if somebody did it on the website."""
    number = record["number"]
    pull = _github(root, f"pulls/{number}")
    if not pull["merged"]:
        if pull["state"] != "open":
            _turn_down(record, "", root)
            raise FixError("That pull request was closed on GitHub, so the fix counts as rejected.")
        head = pull["head"]["sha"]
        _git(root, "fetch", "-q", "origin", record["branch"])
        _refuse(guard.check("HEAD", head, root))
        _wait_for_tests(root, head, progress)
        # With `sha`, GitHub refuses if anything was pushed after these checks.
        _github(root, f"pulls/{number}/merge", "PUT", sha=head, merge_method="merge")
    _git(root, "pull", "-q", "--ff-only", "origin", record["base"])
    if pull["merged"]:
        return datetime.fromisoformat(pull["merged_at"].replace("Z", "+00:00")).timestamp()
    return time.time()


def _wait_for_tests(root: Path, commit: str, progress) -> None:
    started = time.monotonic()
    while True:
        runs = _github(root, f"commits/{commit}/check-runs?per_page=100")["check_runs"]
        done = [r for r in runs if r["status"] == "completed"]
        failed = [r for r in done if r["conclusion"] not in (("success",) if r["name"] == TESTS else FINE)]
        started_too = any(r["name"] == TESTS for r in runs)         # another check can be there first
        waited = time.monotonic() - started
        if failed:
            raise FixError(f"Not merging: the tests failed on GitHub. {failed[0]['html_url']}")
        if started_too and len(done) == len(runs):
            return
        if not started_too and waited > STARTS_WITHIN:
            raise FixError("Not merging: GitHub has not started the tests. Is Actions turned on?")
        if waited > ENDS_WITHIN:
            raise FixError("Not merging yet: the tests on GitHub are still running. Approve again later.")
        progress("github", done=len(done), total=len(runs))
        time.sleep(PAUSE)


def _turn_down(record: dict, why: str, root: Path) -> None:
    """The mistake stays recorded, with the reason, so Rookie can try again."""
    record.update(rejected_at=time.time(), why=why)
    _save(record)
    not_this(record["failed_at"], record["change"], "trainer", why)
    _remove_branch(record, root)


def reject(rid: str | None = None, why: str = "", root: Path = ROOT) -> dict:
    """The trainer's no."""
    record = _waiting(rid)
    if record["number"]:
        if _github(root, f"pulls/{record['number']}")["merged"]:
            raise FixError("Too late for a no: somebody merged it on GitHub. To have the change here too:  "
                           f"{COMMAND} approve")
        if why:
            _github(root, f"issues/{record['number']}/comments", "POST", body=f"Rejected: {why}")
        _github(root, f"pulls/{record['number']}", "PATCH", state="closed")
    _turn_down(record, why, root)
    return record


def waiting_time(record: dict) -> str:
    seconds = int(record["approved_at"] - record["failed_at"])
    if seconds >= 2 * 3600:                     # it waited for its trainer, maybe until the next day
        return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m"
    return f"{seconds // 60}m{seconds % 60:02d}s"
