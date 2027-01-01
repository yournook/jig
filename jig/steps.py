"""The work of an agent as steps that a program judges. Each call looks at what is there, runs what has to be
run, and names the one thing that comes next. So what an agent says about its work decides nothing.

That a new test notices the change is shown with two copies. In the one with the code as it was, the test has to
fail. In the one with the change, it has to pass, because otherwise the copy itself could be the reason."""

import contextlib
import hashlib
import os

from . import evidence
from .copies import copy
from .patterns import matches
from .project import now
from .run import shell, tail

PASSES, FAILS, NOT_BUILT, NONE, SLOW = "passes", "fails", "does not start", "has no test in it", "does not end"
# What has to be true before the last step, in this order.
STEPS = {
    "bug-fix": ("shown", "corrected"),
    "security-finding": ("shown", "corrected"),
    "feature": ("written", "passing", "noticed"),
    "missed-mutant": ("covered", "passing"),
    "flaky-test": ("steady",),
    "remove-feature": ("gone", "passing"),
    "refactoring": ("passing",),
    "split-module": ("passing",),
    "mechanical-change": ("passing",),
    "performance": ("passing",),
    "update-dependency": ("passing",),
    "release": ("passing",),
    "merge-conflict": ("passing",),
    "migrate-data": ("passing",),
    "failed-ci": ("passing",),
    "review-findings": ("passing",),
}
# What is left of them if somebody said why no test can show the change.
WITHOUT_A_TEST = ("gone", "passing", "steady")
TIMES = 3
STOP = "If that cannot be done, say why in your last message and stop"


class Work:
    """The change in one worktree as it is now, also what is not committed."""

    def __init__(self, project, git, claim):
        self.project, self.git, self.claim = project, git, claim
        self.kind, self.test = claim.get("kind", ""), project.settings.test
        self.touched = sorted(git.touched())
        # Everything that belongs to the tests, such as the files that they read, and of that what is a test.
        self.beside = [f for f in self.touched if matches(f, project.settings.tests)]
        self.tests = [f for f in self.beside if counts(project, f)]
        self.code = [f for f in self.touched if f not in self.beside and counts(project, f)]
        self.log, self.found = None, ""

    def there(self, files):
        return [f for f in files if (self.git.folder / f).is_file()]

    def _key(self, how, files):
        """The identity of a run: the same command for the same files on the same base is not run twice."""
        found = hashlib.sha256(f"{how}\0{self.git.fork()}\0{self.test}\0".encode())
        for f in files:
            path = self.git.folder / f
            text = os.readlink(path).encode() if path.is_symlink() else path.read_bytes() if path.is_file() else b"gone"
            found.update(f"{f}\0{len(text)}\0".encode() + text)
        return f"step-{found.hexdigest()[:24]}"

    def _run(self, how, files, changed, folder, proves):
        """Runs the tests that belong to `files` in the folder that `folder` gives, and says how that ended.
        `changed` is everything on which that depends.

        Only an end in `proves` is kept. Any other could have a reason outside of the files, such as a network
        that is down, and must not stay."""
        key = self._key(how, changed)
        self.log = evidence.log_file(self.project, f"{key}.log")
        known = self.project.state.get("records", key)
        if known and self.log.is_file():
            return known["text"]
        gone = [f for f in files if not (self.git.folder / f).is_file()]
        command = " ".join([self.test.command, *(quoted(f) for f in files if f not in gone)])
        with folder() as where:
            code = shell(
                command,
                where,
                self.log,
                self.test.seconds,
                {**evidence.tell(self.project, self.git), "JIG_DELETED": "\n".join(gone)},
            )
        end = self._end(code, self.log.read_text(errors="replace"))
        if end in proves:
            with contextlib.suppress(OSError):
                self.project.state.put("records", key, {"when": now(), "commit": self.git.head(), "text": end})
        return end

    def _end(self, code, said):
        if code is None:
            return SLOW
        if self.test.no_tests.search(said):
            return NONE
        if code == 0:
            return PASSES
        found = self.test.not_built.search(said)
        self.found = found.group().strip() if found else ""
        return NOT_BUILT if found else FAILS

    def after(self, turn=0):
        """How the tests end that the change can affect."""
        files = self.code + self.tests
        return (
            self._run(
                f"after {turn}", files, self.touched, lambda: contextlib.nullcontext(self.git.folder), (PASSES, NONE)
            )
            if files
            else PASSES
        )

    def forget_turns(self):
        """A turn that failed takes back those that passed."""
        for turn in range(TIMES):
            self.project.state.remove("records", self._key(f"after {turn}", self.touched))

    def before(self):
        """How the tests that changed end with the code as it was."""
        return self._run(
            "before",
            self.there(self.tests),
            self.beside,
            lambda: copy(self.git, self.beside, self.test.share),
            (FAILS, NOT_BUILT, NONE),
        )

    def in_a_copy(self):
        """How the same tests end in the same kind of folder, but with the change."""
        return self._run(
            "copy",
            self.there(self.tests),
            self.touched,
            lambda: copy(self.git, self.touched, self.test.share),
            (PASSES,),
        )

    def said(self):
        return tail(self.log, 1500)


def counts(project, file):
    """Whether the settings say that a change of this file needs a test."""
    test = project.settings.test
    return bool(test) and (not test.only or matches(file, test.only))


def quoted(file):
    return "'" + file.replace("'", "'\\''") + "'"


# The steps. Each returns what is to be done, or None if it is done.


def _in_a_test_file(work):
    return f"in a file of its own for tests, which fits one of {' '.join(work.project.settings.tests)}"


def written(work):
    if not work.code:
        return "Write the smallest code that does what the job says."
    if not work.there(work.tests):
        return f"Write a test, {_in_a_test_file(work)}, for what a user or another part can notice, and for each case that can go wrong. {STOP}."
    return None


def covered(work):
    if work.there(work.tests):
        return None
    return f"Write a test, {_in_a_test_file(work)}, for what a user or another part notices if the code is wrong there. {STOP}."


def shown(work):
    if not work.there(work.tests):
        return (
            f"Find the cause in the code. Then write a test, {_in_a_test_file(work)}, that brings it about and fails. "
            "Correct nothing yet. If no test can show it, say why in your last message and stop."
        )
    end = work.before()
    if end == FAILS:
        return None
    if end == PASSES:
        return f"The changed tests pass with the code as it was, so they do not show the fault. Change the test until it does. {STOP}."
    if end == NONE:
        return (
            "With the code as it was, none of the changed tests runs, probably because only your code names their file. "
            f"Put the test into a file that runs already. {STOP}:\n{work.said()}"
        )
    if end == SLOW:
        return _slow(work)
    return (
        f"With the code as it was, the changed tests do not even start, so they show no fault: the output has `{work.found}`. Write the test so that "
        f"it needs nothing that your change brings. If this text is the fault itself, say so in your last message and stop:\n{work.said()}"
    )


def _slow(work):
    return (
        f"With the code as it was, the changed tests do not end in {work.test.seconds} seconds. Give the test a short time limit of its own, "
        f"so that it fails instead of waiting. {STOP}. The output so far: {work.log}"
    )


def corrected(work):
    if not work.code:
        work.before()
        return f"The test fails without a correction, as it has to. Make the smallest change that removes the cause, and look for the same mistake elsewhere:\n{work.said()}"
    return passing(work) or proved(work)


def proved(work):
    """That the test failed because of the code, and not because of the folder in which it ran."""
    if work.in_a_copy() == PASSES:
        return None
    return (
        "With your change, the changed tests pass here, but not in a new copy of the files. So nobody can say why they fail without it. "
        "If a file is missing there because Git ignores it, `share` in the section [test] of jig.toml has to name it: say so in your last "
        f"message and stop. If the test depends on its folder, change the test:\n{work.said()}"
    )


def passing(work, turn=0):
    end = work.after(turn)
    if end == PASSES or end == NONE and not work.there(work.tests):
        return None
    if end == NONE:
        return f"None of the changed tests runs. Their file has to be named where the tests of this project are listed, or needs another name:\n{work.said()}"
    if end == SLOW:
        return f"The tests do not end in {work.test.seconds} seconds. Find out what waits. Their output: {work.log}"
    return f"Make this right in the code, and not in the test unless the test is wrong. A run {end}:\n{work.said()}"


def noticed(work):
    end = work.before()
    if end == SLOW:
        return _slow(work)
    if end == PASSES:
        return f"The changed tests pass without your code too, so they do not notice it. Test what is new. {STOP}."
    return proved(work)


def steady(work):
    for turn in range(TIMES):
        if said := passing(work, turn):
            work.forget_turns()
            return f"This was run {turn + 1} of {TIMES}. {said}"
    return None


def gone(work):
    names = work.claim.get("gone", ())
    found = work.git.places(names, work.claim["touches"])
    if not found:
        return None
    more = f"\nand {len(found) - 20} more" if len(found) > 20 else ""
    return f"Take these out too, with all that only they needed. If one has to stay, say why in your last message and stop:\n{chr(10).join(found[:20])}{more}"


JUDGES = {f.__name__: f for f in (written, covered, shown, corrected, passing, noticed, steady, gone)}


def names(project, kind, claim=None):
    """The steps before the last one that a program can judge in this project."""
    can = {"gone"} if claim is None or claim.get("gone") else set()
    if project.settings.test:
        can |= JUDGES.keys() - {"gone"}
    return [n for n in STEPS.get(kind, ()) if n in can]


def led(project, kind):
    """Whether the steps say enough about work of this kind, so that nobody needs a text about it."""
    return bool(project.settings.test) and kind in STEPS


def left(project, git, claim, no_test=""):
    """The number of the first step that is not done, how many there are, and what is to be done. Or None.

    `no_test` is why no test can show the change, if somebody other than its agent said so."""
    work = Work(project, git, claim)
    todo = names(project, work.kind, claim)
    if project.settings.test and work.touched and not (work.code or work.tests):
        # Only what no test is about, such as a document.
        todo = [n for n in todo if n == "gone"]
    elif todo and (no_test or git.clean() and evidence.verdict(project, git, evidence.NO_TEST, "patch")):
        todo = [n for n in todo if n in WITHOUT_A_TEST] or ["passing"]
    for n, name in enumerate(todo, 1):
        if said := JUDGES[name](work):
            return n, len(todo) + 1, said
    return None
