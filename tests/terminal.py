"""A terminal that is none, in which a program runs, and a screen that shows what it has drawn."""

import contextlib
import fcntl
import os
import pty
import re
import select
import signal
import struct
import subprocess
import termios
import time

# The seconds that a program in a terminal may take, from its start to its end.
LIMIT = 60


class Terminal:
    """Runs a command in a terminal of its own. `said` has all that it wrote."""

    def __init__(self, command, columns=80, height=24, **more):
        self.ours, self.theirs = pty.openpty()
        self.columns, self.raw, self.said = columns, b"", ""
        self.limit = time.monotonic() + LIMIT
        fcntl.ioctl(self.theirs, termios.TIOCSWINSZ, struct.pack("HHHH", height, columns, 0, 0))
        self.settings = self.now()
        env = {"TERM": "xterm", **{k: v for k, v in os.environ.items() if k not in ("TERM", "NO_COLOR")}}
        env.update(more.pop("env", {}))
        self.child = subprocess.Popen(
            command, stdin=self.theirs, stdout=self.theirs, stderr=self.theirs, start_new_session=True, env=env, **more
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        # Also what the command has started. Its group is gone if all of it has ended.
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(self.child.pid, signal.SIGKILL)
        self.child.wait()
        os.close(self.ours)
        os.close(self.theirs)

    def until(self, text, times=1, after=""):
        """Reads until it has written this so many times, or so many times after the last `after`."""
        while (self.said.rpartition(after)[2] if after else self.said).count(text) < times:
            if not self.read():
                raise AssertionError(f"{text!r} did not come before it ended with {self.child.poll()}: {self.said}")

    def read(self):
        """Reads what comes next, and says whether anything did before the program ended. Nothing waits longer
        than the limit of this terminal."""
        while time.monotonic() < self.limit:
            # It can write between the two looks, so the first one is at the program.
            ended, new = self.child.poll() is not None, b""
            if select.select([self.ours], [], [], 0 if ended else 0.05)[0]:
                # A terminal can be gone before the program is. Then it gives nothing at once, or an error.
                with contextlib.suppress(OSError):
                    new = os.read(self.ours, 65536)
                if not new and not ended:
                    time.sleep(0.05)
            if new:
                # A letter can come in parts, but never half of an answer.
                self.raw += new
                self.said = self.raw.decode(errors="replace").replace("\r\n", "\n")
                return True
            if ended:
                return False
        raise AssertionError(f"{self.child.args} has not ended after {LIMIT} seconds: {self.said[-2000:]}")

    def type(self, *keys):
        for k in keys:
            os.write(self.ours, k if isinstance(k, bytes) else k.encode())

    def end(self):
        """Waits for its end, and returns its exit code."""
        while self.read():
            pass
        return self.child.returncode

    def now(self):
        """The settings of the terminal at this moment, without a note that the system writes there for itself."""
        found = termios.tcgetattr(self.theirs)
        found[3] &= ~getattr(termios, "PENDIN", 0)
        return found

    def screen(self, cells):
        """The rows that a person sees. `cells` says how wide a letter is."""
        rows, at, used = [""], 0, 0
        for part in re.findall(r"\x1b\[\d*[A-Za-z]|.", self.said, re.S):
            if part == "\n":
                at, used = at + 1, 0
            elif part == "\r":
                used = 0
            elif part[0] == "\x1b" and part[-1] == "A":
                at = max(0, at - int(part[2:-1]))
            elif part[0] == "\x1b" and part[-1] == "J":
                rows[at:] = [""]
            elif part[0] != "\x1b":
                if used + cells(part) > self.columns:
                    at, used = at + 1, 0
                rows += [""] * (at + 1 - len(rows))
                rows[at] = (rows[at] if used else "") + part
                used += cells(part)
            rows += [""] * (at + 1 - len(rows))
        return rows
