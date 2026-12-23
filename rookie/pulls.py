"""Puts a repair on a branch of its own, as a GitHub pull request if you like, and
merges it only when a person says yes.

The yes is not enough by itself: rookie/guard.py checks what the change touches,
and with a pull request the tests on GitHub have to pass first. One fix waits at a
time, because each one records the model's answers to the old mistakes again.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from . import guard, words
from .config import COMMAND, ROOT, state_dir
from .fix import Case, FixError, Repair, not_this, test_file
from .gate import Ledger, Policy

AUTHOR = "Rookie <rookie@localhost>"
SAID_NO = {"tests": "The tests said no", "trainer": "The trainer said no", "guard": "Refused before testing"}
FINE = ("success", "neutral", "skipped")
GROUPS = {"visible test calls": "practice calls", "hidden test calls": "hidden calls"}
PAUSE, STARTS_WITHIN, ENDS_WITHIN = 4, 90, 900      # seconds, waiting for the tests on GitHub


# ------------------------------------------------------------- git and GitHub

def _run(command: list, cwd: Path) -> str:
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError:
        raise FixError(f"{command[0]} is not installed.") from None
    if done.returncode:
        raise FixError(f"{' '.join(command[:3])} failed: {done.stderr.strip() or done.stdout.strip()}")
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
    _git(root, "add", "-A", "skills", "tests")
    _git(root, *identity(root), "commit", "-q", "-m",
         "Rookie learns from the calls and the trainer", "--", "skills", "tests")


def check_ready(root: Path = ROOT, pr: bool = False) -> None:
    """Checked before a repair starts, so no money goes into a fix that cannot be kept."""
    try:
        _git(root, "rev-parse", "--verify", "HEAD")
    except FixError:
        raise FixError("Fixes are git branches, so this needs a git repository with a commit.") from None
    if _git(root, "status", "--porcelain", "--", "skills", "tests"):
        raise FixError("There are changes that are not committed yet. Do that first:  "
                       "git add skills tests && git commit -m 'What Rookie knows now'")
    if pending():
        raise FixError(f"{pending()[-1]['id']} is still waiting for your answer: "
                       f"{COMMAND} approve, or reject.")
    if pr:
        if not shutil.which("gh"):
            raise FixError("A pull request needs the GitHub CLI: https://cli.github.com")
        base = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
        try:
            ahead = _git(root, "rev-list", "--count", f"origin/{base}..{base}")
        except FixError:
            raise FixError(f"Put the repository on GitHub first: git push -u origin {base}") from None
        if ahead != "0":
            raise FixError(f"Push {base} first (git push), so the pull request shows only the fix.")
        if not _github(root).get("permissions", {}).get("push"):
            raise FixError("The GitHub CLI may not write to this repository. Try: gh auth login")


# ------------------------------------------------------------- the proposal

def scores(check) -> list[list[str]]:
    """The test calls that went right, before and after the change."""
    rows = [["the failed call", "no" if check.reproduced else "yes on replay", "yes"]]
    for group, (passed, total) in check.after.items():
        rows.append([GROUPS.get(group, group), f"{check.before[group][0]}/{total}", f"{passed}/{total}"])
    return rows


def ran_again(check) -> str:
    return (f"With the change, {check.ran} of the {sum(n for _, n in check.after.values())} test calls "
            "were run again. The others never opened this skill, so nothing changed for them.")


def text(result: Repair) -> str:
    """The body of a pull request: everything a trainer needs to decide."""
    case, check = result.case, result.check
    lines = [f"**What went wrong** ({case.origin})", ""]
    lines += [f"- {words.problem(problem)}" for problem in case.problems]
    if case.note:
        lines += ["", f"Trainer's note: {case.note}"]
    if case.changed_mind:
        lines += ["", f"The trainer's answer to Rookie's question was: “{words.SIDES['handbook']}” What they say last "
                      "counts, so the test calls follow it too."]
    if case.tried:
        lines += ["", "**Tried before**", ""]
        lines += [f"{number}. {SAID_NO[tried['by']]}: {words.plainly(tried['why']) or 'no reason given'}"
                  for number, tried in enumerate(case.tried, 1)]
    lines += ["", f"**The change**, in `skills/{result.proposal['skill']}.md` only", "", "```diff"]
    lines += [f"-{r.line()[1:]}" for r in result.removed] + [f"+{r.line()[1:]}" for r in result.added]
    lines += ["```", "", "Rookie wrote every added line itself, so check that each one is what you want.", "",
              words.plainly(result.proposal["why"]), "", "**Test calls that went right**", "",
              "| | before | after |", "|---|---|---|", *(f"| {' | '.join(row)} |" for row in scores(check)),
              "", ran_again(check), "", "**The call**", "", "```", *spoken(case), "```", "",
              f"Model: {result.model}. Proposed and tested in {result.seconds:.0f}s, "
              f"attempt {result.attempts}."]
    return "\n".join(lines) + "\n"


def spoken(case: Case) -> list[str]:
    return [line for line in case.transcript if not line.startswith("(")]


def publish(result: Repair, root: Path = ROOT, open_pr: bool = False) -> dict:
    """Commit the change on its own branch; push it and open a pull request if asked."""
    case, skill, rid = result.case, result.proposal["skill"], result.case.scenario.id
    base = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    branch = f"rookie/fix-{rid}"
    if _git(root, "branch", "--list", branch):
        branch += f"-{int(time.time())}"
    title = f"Rookie fixes mistake {rid} in {skill}"
    tree = result.work / "tree"
    _git(root, "worktree", "add", "-q", "-b", branch, str(tree), "HEAD")
    try:
        shutil.copy(result.work / "skills" / f"{skill}.md", tree / "skills" / f"{skill}.md")
        tests = tree / "tests" / "regressions"
        tests.mkdir(parents=True, exist_ok=True)
        (tests / f"{rid}.json").write_text(test_file(result), encoding="utf-8")
        shutil.copy(result.work / "answers.jsonl", tree / "tests" / "saved_answers.jsonl")
        _git(tree, "add", "skills", "tests")
        _git(tree, *identity(tree), "commit", "-q", "--author", AUTHOR,
             "-m", f"{title}\n\n{result.proposal['why']}")
    finally:
        _git(root, "worktree", "remove", "--force", str(tree))
    _refuse(guard.check(base, branch, root))

    folder = state_dir() / "pr"
    folder.mkdir(exist_ok=True)
    body = folder / f"{rid}.md"
    body.write_text(text(result), encoding="utf-8")
    record = {"id": rid, "title": title, "branch": branch, "base": base, "skill": skill,
              "change": result.change(), "url": None, "number": None, "body": str(body),
              "failed_at": case.failed_at, "proposed_at": time.time(), "approved_at": None,
              "rejected_at": None}
    _save(record)
    if open_pr:
        _git(root, "push", "-q", "-u", "origin", branch)
        pull = _github(root, "pulls", "POST", title=title, head=branch, base=base, body=text(result))
        record.update(url=pull["html_url"], number=pull["number"])
        _save(record)
    return record


# ------------------------------------------------------------- the answer

def _save(record: dict) -> None:
    (state_dir() / "pr" / f"{record['id']}.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8")


def _refuse(problems: list) -> None:
    if problems:
        raise FixError("Not merging, the change touches more than it may: " + "; ".join(problems))


def pending() -> list[dict]:
    found = [json.loads(p.read_text(encoding="utf-8")) for p in (state_dir() / "pr").glob("R*.json")]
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
    _git(root, "branch", "-q", "-D", record["branch"])
    record["approved_at"] = approved_at
    _save(record)
    mistake = state_dir() / "mistake.json"
    if mistake.exists() and json.loads(mistake.read_text("utf-8"))["failed_at"] == record["failed_at"]:
        mistake.unlink()
    ledger = Ledger(Policy())
    if record["skill"] in ledger.data:          # the rules changed, so the clean run starts over
        ledger.data[record["skill"]]["streak"] = 0
        ledger.save()
    return record


def _merge_on_github(record: dict, root: Path, progress) -> float:
    """Returns when it was merged, which is earlier if somebody did it on the website."""
    number = record["number"]
    pull = _github(root, f"pulls/{number}")
    if not pull["merged"]:
        if pull["state"] != "open":
            _reject(record, "Closed on GitHub.")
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
        runs = _github(root, f"commits/{commit}/check-runs")["check_runs"]
        done = [r for r in runs if r["status"] == "completed"]
        failed = [r for r in done if r["conclusion"] not in FINE]
        waited = time.monotonic() - started
        if failed:
            raise FixError(f"Not merging: the tests failed on GitHub. {failed[0]['html_url']}")
        if runs and len(done) == len(runs):
            return
        if not runs and waited > STARTS_WITHIN:
            raise FixError("Not merging: GitHub has not started the tests. Is Actions turned on?")
        if waited > ENDS_WITHIN:
            raise FixError("Not merging yet: the tests on GitHub are still running. Approve again later.")
        progress("github", done=len(done), total=len(runs))
        time.sleep(PAUSE)


def _reject(record: dict, why: str) -> None:
    record.update(rejected_at=time.time(), why=why)
    _save(record)


def reject(rid: str | None = None, why: str = "", root: Path = ROOT) -> dict:
    """The trainer's no. The mistake stays recorded, with the reason, so Rookie can try again."""
    record = _waiting(rid)
    if record["number"]:
        if why:
            _github(root, f"issues/{record['number']}/comments", "POST", body=f"Rejected: {why}")
        _github(root, f"pulls/{record['number']}", "PATCH", state="closed")
    if _git(root, "branch", "--list", record["branch"]):
        _git(root, "branch", "-q", "-D", record["branch"])
    _reject(record, why)
    not_this(record["failed_at"], record["change"], "trainer", why)
    return record


def waiting_time(record: dict) -> str:
    seconds = int(record["approved_at"] - record["failed_at"])
    return f"{seconds // 60}m{seconds % 60:02d}s"
