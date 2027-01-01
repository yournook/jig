"""nook, through its program `nook`, and whether it is there at all: `nook.absent` is the one place that decides
that. Without nook there are no tasks, and work goes the way of `jig work`. If nook is there and does not
answer, that is a refusal, because nobody knows then what others work on.

All names of nook that jig uses are in the lists below, in the code and in the texts for agents and
people. The tests hold that. To compare them with a version of nook, give the folder of its source to
`python3 tests/nook_source.py DIR`."""

import json
import os
import shlex
import shutil
import tempfile
import time
from functools import cached_property
from pathlib import Path
from subprocess import CompletedProcess

from .run import Refused, run, shell

# The shape of `nook status --json`.
VERSION = 2
# Commands with their options. jig runs the first four, and its texts name the others.
COMMANDS = {
    "run": {"--issue", "--agent", "--after", "--scope", "--title"},
    "status": {"--json"},
    "task approve": set(),
    "task pr": set(),
    "init": set(),
    "lead": set(),
    "project stop": set(),
    "task fix": set(),
    "task recheck": {"--yes"},
    "task resume": set(),
    "task retry": set(),
    "task stop": set(),
}
# Fields of the JSON: of each task in the list, of one task, and of what is in it.
IN_LIST = ("id", "branch", "state")
IN_TASK = (*IN_LIST, "commit", "worktree", "prompt", "issue", "pull_request", "checks")
# These are read only with `passed_in_nook`, because an older nook may not have all of them.
IN_RESULT = ("state", "commit", "agent_runs", "needs_you")
IN_RUN = ("agent",)
IN_NEEDS_YOU = ("causes",)
IN_CAUSE = ("kind", "text")
IN_CHECK = ("name", "outcome", "commit")
IN_ISSUE = ("number", "title")
IN_PULL_REQUEST = ("title",)
# What nook says about a repository that is none of its projects.
UNREGISTERED = "is not registered with nook"
# States of a task, and the result of a check, that jig looks for or names.
STATES = {
    "waiting",
    "queued",
    "preparing",
    "running",
    "verifying",
    "needs_review",
    "passed",
    "failed",
    "error",
    "merged",
    "cleaned",
    "dropped",
}
PASSED = "passed"
# Why a task that has passed still waits for a person, so that nook itself does not push it: what it began with
# has changed since. Its other causes are about its pull request or a push that failed.
HELD_BACK = {"earlier_changed", "update_conflict", "update_failed"}
# nook could not push it, and does not try again.
PUSH_FAILED = "push_failed"
# Keys of `[[agent]]` and `[[gate]]` in nook.toml. The agent of jig takes over all other keys too.
AGENT_KEYS = {"name", "kind", "command", "args", "prompt", "timeout"}
GATE_KEYS = {"name", "command", "timeout"}
# Variables that nook sets, for an agent and for a gate.
VARIABLES = {"NOOK_TASK_ID", "NOOK_DIFF"}

CLOSED = {"merged", "cleaned", "dropped"}
DONE = CLOSED | {"passed"}


def only(names, found, what):
    """The fields of an answer that jig knows. One that is gone is a refusal and no guess."""
    gone = [n for n in names if n not in found]
    if gone:
        raise Refused(
            f"the JSON of `nook status` has no {', '.join(gone)} in {what}, so this jig does not fit this nook"
        )
    return {n: found[n] for n in names}


class Nook:
    """The tasks of the project whose clone is in `folder`. With `seconds`, all answers together may take that long."""

    def __init__(self, folder, seconds=None):
        self.folder = folder
        self.until = None if seconds is None else time.monotonic() + seconds

    def call(self, *args, ok=False):
        if self.until is None:
            return run(["nook", *args], cwd=self.folder, ok=ok)
        return self._in_time(args, ok, max(0, self.until - time.monotonic()))

    def _in_time(self, args, ok, left):
        """The same within the seconds that are left. Then nook is stopped, with all that it has started."""
        command = shlex.join(["nook", *args])
        with tempfile.TemporaryDirectory(prefix="jig-") as folder:
            answer, errors = Path(folder, "answer"), Path(folder, "errors")
            code = shell(f"{command} 2>{shlex.quote(str(errors))}", self.folder, answer, left)
            if code is None:
                raise Refused(f"`{command}` did not answer in time")
            done = CompletedProcess(args, code, *(f.read_text(errors="replace") for f in (answer, errors)))
        if code and not ok:
            raise Refused(f"`{command}` failed: {done.stderr.strip()[-800:]}")
        return done

    @cached_property
    def absent(self):
        """Why this project does without nook, or None if it does not. In a task, nook is there."""
        if os.environ.get("NOOK_TASK_ID"):
            return None
        if not shutil.which("nook"):
            return "the program `nook` is not installed"
        return "nook does not know this project" if self._strange(self.call("status", "--json", ok=True)) else None

    def _strange(self, done):
        return bool(done.returncode) and UNREGISTERED in done.stderr

    def need(self, word, instead):
        """Refuses what only nook can do, with what to do instead."""
        if self.absent:
            raise Refused(f"{word}: this needs nook, and {self.absent}. Without it: {instead}")

    def only(self, text, otherwise=""):
        """A text that is about nook, if it is there."""
        return otherwise if self.absent else text

    def begin(self, issue):
        """The command, without its paths, that begins an issue here."""
        return f"start {issue}" if not self.absent else f"work issue-{issue} --issue {issue}"

    def _json(self, *args):
        answer = json.loads(self.call("status", *args, "--json").stdout)
        if answer.get("version") != VERSION:
            raise Refused(
                f"`nook status --json` has the shape {answer.get('version')}, and this jig knows only {VERSION}"
            )
        return answer

    def tasks(self):
        """All tasks, or none without nook."""
        if self.absent:
            return []
        return [only(IN_LIST, t, "a task") for t in only(("tasks",), self._json(), "the list")["tasks"]]

    def _one(self, number, names):
        return only(names, only(("task",), self._json(str(number)), "the answer")["task"], "one task")

    def task(self, number):
        t = self._one(number, IN_TASK)
        t["checks"] = [only(IN_CHECK, c, "a check") for c in t["checks"]]
        for key, names in (("issue", IN_ISSUE), ("pull_request", IN_PULL_REQUEST)):
            t[key] = t[key] and only(names, t[key], key)
        return t

    def task_of(self, branch):
        """The open task that works on a branch, or None."""
        return next((t for t in self.tasks() if t["branch"] == branch and t["state"] not in CLOSED), None)

    def result(self, number):
        """What nook alone says of a task: its state, the commit of its checks, the agents of all its runs, and why it
        needs somebody, as pairs of a kind and a text."""
        t = self._one(number, IN_RESULT)
        needs = only(IN_NEEDS_YOU, t["needs_you"], "`needs_you`")["causes"] if t["needs_you"] else ()
        return {
            "state": t["state"],
            "commit": t["commit"],
            "agents": {only(IN_RUN, r, "a run")["agent"] for r in t["agent_runs"]},
            "needs": tuple((c["kind"], c["text"]) for c in (only(IN_CAUSE, c, "a cause") for c in needs)),
        }


def not_passed(result, commit):
    """Why a task has not passed with exactly this commit, or None if it has. nook keeps a task that needs a person in
    `needs_review` until they approve it, so one that has passed needs nobody, but for what is in `HELD_BACK`. Pure."""
    if result["state"] != PASSED:
        return f"its task is {result['state']}"
    if result["commit"] != commit:
        return "its task passed with another commit"
    held = [text for kind, text in result["needs"] if kind in HELD_BACK]
    return f"its task waits for a person: {'; '.join(held)}" if held else None


def title(task):
    """The title of the pull request that nook has opened or would open. A title that somebody gave to
    `nook run --title` is not known before that."""
    named = task["pull_request"] or task["issue"]
    return named["title"] if named else ((task["prompt"] or "").strip().splitlines() or [""])[0]


def passed_gates(task, commit):
    """The names of the gates that passed on a commit when they ran last."""
    last = {}
    for c in task["checks"]:
        last[c["name"]] = c
    return {n for n, c in last.items() if c["outcome"] == PASSED and c["commit"] == commit}
