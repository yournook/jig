"""nook, through its program `nook`, and whether it is there at all: `nook.absent` is the one place that decides
that. Without nook there are no tasks, and work goes the way of `jig work`. If nook is there and does not
answer, that is a refusal, because nobody knows then what others work on.

All names of nook that jig uses are in the lists below, in the code and in the texts for agents and
people. The tests hold that. To compare them with a version of nook, give the folder of its source to
`python3 tests/nook_source.py DIR`."""

import json
import os
import shutil
from functools import cached_property

from .run import Refused, run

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
    """The tasks of the project whose clone is in `folder`."""

    def __init__(self, folder):
        self.folder = folder

    def call(self, *args, ok=False):
        return run(["nook", *args], cwd=self.folder, ok=ok)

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

    def task(self, number):
        t = only(IN_TASK, only(("task",), self._json(str(number)), "the answer")["task"], "one task")
        t["checks"] = [only(IN_CHECK, c, "a check") for c in t["checks"]]
        for key, names in (("issue", IN_ISSUE), ("pull_request", IN_PULL_REQUEST)):
            t[key] = t[key] and only(names, t[key], key)
        return t

    def task_of(self, branch):
        """The open task that works on a branch, or None."""
        return next((t for t in self.tasks() if t["branch"] == branch and t["state"] not in CLOSED), None)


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
