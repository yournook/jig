"""The line for heavy commands: who comes next, and what is left when a process is gone, with real processes."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

from world import ROOT

from jig import queue, run

JIG = [sys.executable, str(ROOT / "bin" / "jig")]


def ticket(name, kind="build", alone=False):
    return {"name": name, "kind": kind, "alone": alone}


class Turn(unittest.TestCase):
    def runs(self, *tickets, slots=2):
        return [t["name"] for t in tickets if queue.turn(tickets, t["name"], slots)]

    def test_the_first_ones_of_each_kind(self):
        self.assertEqual(self.runs(ticket("1"), ticket("2"), ticket("3"), ticket("4", "measure")), ["1", "2", "4"])

    def test_nobody_overtakes_one_that_is_alone(self):
        self.assertEqual(self.runs(ticket("1"), ticket("2", alone=True), ticket("3"), ticket("4", "measure")), ["1"])
        self.assertEqual(self.runs(ticket("2", alone=True), ticket("3"), ticket("4", "measure")), ["2"])
        self.assertEqual(self.runs(ticket("3"), ticket("4", "measure"), ticket("5")), ["3", "4", "5"])

    def test_small_and_large_machines(self):
        self.assertEqual([queue.kinds(c, g)["build"] for c, g in ((1, 1), (4, 64), (12, 16), (12, 64))], [1, 1, 2, 4])
        self.assertEqual(queue.kinds(4, 8, (("build", 5), ("database", 1))), {"build": 5, "measure": 1, "database": 1})

    def test_no_signal_goes_to_everybody(self):
        for pid in (0, 1, -1):
            with unittest.mock.patch.object(os, "killpg", side_effect=AssertionError):
                run.group(unittest.mock.Mock(pid=pid), signal.SIGTERM)


class Processes(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory(prefix="jig-test-")
        self.addCleanup(top.cleanup)
        self.top = Path(os.path.realpath(top.name))
        self.env = {
            **{k: v for k, v in os.environ.items() if not k.startswith(("JIG_", "NOOK_", "GIT_"))},
            "HOME": str(self.top),
        }
        self.out = self.top / "out"
        (self.top / "jig.toml").write_text('[[queue]]\nname = "one"\nslots = 1\n')
        subprocess.run(["git", "init", "-q", str(self.top)], check=True, env=self.env)

    def start(self, script, *options, kind="one", **more):
        child = subprocess.Popen(
            [*JIG, "queue", "--kind", kind, *options, "--", "sh", "-c", script],
            cwd=self.top,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            **more,
        )
        self.addCleanup(self.end, child)
        return child

    def end(self, child):
        (self.top / "go").touch()
        if child.poll() is None:
            child.send_signal(signal.SIGTERM)
        child.communicate(timeout=60)

    def until(self, what):
        end = time.time() + 60
        while not what():
            self.assertLess(time.time(), end, "waited in vain")
            time.sleep(0.05)

    def waits(self, script, count, *options, **more):
        """Starts a command, and waits until so many are in the line."""
        child = self.start(script, *options, **more)
        self.until(lambda: len(self.tickets()) == count)
        return child

    def tickets(self):
        return [
            json.loads(f.read_text().splitlines()[0])
            for f in sorted(self.top.glob(".local/state/jig/queue/*.ticket"))
            if f.read_text()
        ]

    def holder(self):
        """A command that holds the only place until the file `go` is there."""
        child = self.start("echo began >> out; while ! test -e go; do sleep 0.05; done")
        self.until(self.out.exists)
        return child

    def gone(self, pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        return False

    def test_the_order_also_when_one_that_waits_is_killed(self):
        self.holder()
        second, killed = self.waits("echo 2 >> out", 2), self.waits("echo no >> out", 3)
        alone, last = self.waits("echo alone >> out", 4, "--alone"), self.waits("echo last >> out", 5, kind="build")
        killed.kill()
        killed.wait()
        listed = subprocess.run(
            [*JIG, "queue", "--list"], cwd=self.top, env=self.env, capture_output=True, text=True
        ).stdout
        self.assertEqual((listed.count("runs since"), listed.count("waits since")), (1, 3), listed)
        (self.top / "go").touch()
        for child in (second, alone, last):
            child.communicate(timeout=60)
        self.assertEqual(self.out.read_text().split(), ["began", "2", "alone", "last"])
        self.assertEqual(self.tickets(), [])

    def test_a_dead_holder_frees_its_place(self):
        first = self.holder()
        second = self.waits("echo 2 >> out", 2)
        first.kill()
        second.communicate(timeout=60)
        self.assertEqual(self.out.read_text().split(), ["began", "2"])
        (self.top / "go").touch()  # The command of the first one is still there.

    def test_the_ends_of_a_command(self):
        for script, code in (("echo said; exit 7", 7), ("kill -TERM $$", 143)):
            child = self.start(script)
            said, _ = child.communicate(timeout=60)
            self.assertEqual(child.returncode, code)
        self.assertEqual(
            self.start("echo said; cat", stdin=subprocess.PIPE).communicate("in", timeout=60)[0], "said\nin"
        )
        missing = subprocess.run(
            [*JIG, "queue", "--", "no-such-program"], cwd=self.top, env=self.env, capture_output=True, text=True
        )
        self.assertEqual((missing.returncode, "Traceback" in missing.stderr), (127, False), missing.stderr)

    def test_an_interrupt_and_the_limit_end_all_that_it_started(self):
        script = "sleep 300 & echo $! > inner; sleep 300"
        for end, code in ((signal.SIGINT, 130), (None, 124)):
            (self.top / "inner").unlink(missing_ok=True)
            child = self.start(script, *([] if end else ["--limit", "2"]))
            self.until(lambda: (self.top / "inner").exists() and (self.top / "inner").read_text().strip())
            if end:
                child.send_signal(end)
            child.communicate(timeout=60)
            self.assertEqual(child.returncode, code)
            self.until(lambda: self.gone(int((self.top / "inner").read_text())))

    def test_a_queue_in_a_queue_does_not_wait_for_itself(self):
        inner = " ".join(JIG) + " queue --kind one -- echo inside"
        said, err = self.start(inner).communicate(timeout=60)
        self.assertEqual(said, "inside\n")
        self.assertIn("inside of a command that has a place already", err)

    def test_what_it_does_not_run(self):
        for args, says in (
            (["--kind", "magic", "--", "true"], "there is no kind magic. There are: build, measure, one"),
            ([], "the command is missing"),
        ):
            done = subprocess.run([*JIG, "queue", *args], cwd=self.top, env=self.env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 1)
            self.assertIn(says, done.stderr)


if __name__ == "__main__":
    unittest.main()
