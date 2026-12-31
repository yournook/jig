"""Every order in which things can happen, tried one by one with the real code in a small world: a command
stops before each thing that it changes, somebody else acts between any two of its steps, and everything
that belongs to a pull request comes in every order."""

import contextlib
import shutil
import unittest
import unittest.mock

from world import World

from jig import run
from jig.git import Git
from jig.github import GitHub
from jig.nook import Nook
from jig.project import State

GIT_WRITES = {"add", "commit", "merge", "push", "worktree", "branch"}


class Stopped(BaseException):
    """The program is gone, as after a `kill`."""


class Points:
    """Calls `act` before the step number `at` of a command. With `writes`, only what changes something
    counts, because a stop before a look is the same as one after the last change."""

    def __init__(self, act, at, writes):
        self.act, self.at, self.writes, self.seen, self.off = act, at, writes, 0, False
        self.locked = False

    def step(self, writes):
        if self.off or self.writes and not writes:
            return
        self.seen += 1
        if self.seen == self.at + 1:
            self.off = True
            try:
                self.act(self)
            finally:
                self.off = False

    @contextlib.contextmanager
    def on(self):
        def around(of, name, writes):
            real = getattr(of, name)

            def call(it, *args, **more):
                self.step(writes(args))
                return real(it, *args, **more)

            return unittest.mock.patch.object(of, name, call)

        real_lock, points = State.lock, self

        @contextlib.contextmanager
        def lock(state):
            with real_lock(state):
                points.locked = True
                try:
                    yield
                finally:
                    points.locked = False

        with (
            around(Git, "call", lambda a: a[0] in GIT_WRITES and "list" not in a and "--show-current" not in a),
            around(GitHub, "call", lambda a: a[:1] == ("pr",) and a[1] in ("create", "edit", "merge")),
            around(Nook, "call", lambda a: a[0] in ("run", "task")),
            around(State, "put", lambda _: True),
            around(State, "remove", lambda _: True),
            unittest.mock.patch.object(State, "lock", lock),
            # Otherwise the steps would come in another order each time.
            unittest.mock.patch.object(run, "WORKERS", 1),
        ):
            yield self


class Orders(World):
    settings = """[work]
min_free_gb = 0
[[check]]
name = "fine"
command = "true"
[[evidence]]
name = "review"
belongs_to = "patch"
[[evidence]]
name = "tests"
belongs_to = "commit"
command = "true"
[[evidence]]
name = "screens"
belongs_to = "files"
only = ["docs/**"]
command = "true"
person = true
"""

    def setUp(self):
        super().setUp()
        self.brief, self.text = self.top / "brief", self.top / "text"
        self.brief.write_text("x")
        self.text.write_text("Closes #" + "12")

    def keep(self, name="kept"):
        """Copies the world, so that it can begin again from here."""
        kept = self.top.with_name(f"{self.top.name}-{name}")
        shutil.copytree(self.top, kept, symlinks=True)
        self.addCleanup(shutil.rmtree, kept, ignore_errors=True)
        return kept

    def back_to(self, kept):
        shutil.rmtree(self.top)
        shutil.copytree(kept, self.top, symlinks=True)

    def each_point(self, act, command, writes=False):
        """Runs a command once for each of its steps, with `act` before that step, and gives what it said."""
        kept, at = self.keep(), 0
        while True:
            self.back_to(kept)
            points = Points(act, at, writes)
            with points.on():
                try:
                    said = self.jig(*command)
                except Stopped:
                    said = None
            if points.seen <= at:
                self.assertGreater(at, 2, "the command has hardly any steps, so nothing was tried")
                shutil.rmtree(kept)
                return
            yield at, said
            at += 1

    def ready(self, branch="own"):
        """A worktree with everything that a pull request needs."""
        t = self.tree(branch, {"app/add.py": "x = 1\n"})
        self.reviewed(t)
        self.lets("evidence", "tests", t)
        return t

    def stops(self, *command, end):
        """Stops a command before each change that it makes, and calls it again."""

        def stop(_):
            raise Stopped

        for at, _ in self.each_point(stop, command, writes=True):
            code, said = self.jig(*command)
            end(f"{command[0]}, before change {at}: {said}", code)
