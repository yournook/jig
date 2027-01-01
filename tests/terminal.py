"""A terminal that is none, in which a program runs, and a screen that shows what it has drawn."""

import fcntl
import os
import pty
import re
import select
import struct
import subprocess
import termios
import time


class Terminal:
    """Runs a command in a terminal of its own. `said` has all that it wrote."""

    def __init__(self, command, columns=80, height=24, **more):
        self.ours, self.theirs = pty.openpty()
        self.columns, self.said = columns, ""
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
        if self.child.poll() is None:
            self.child.kill()
        self.child.wait()
        os.close(self.ours)
        os.close(self.theirs)

    def until(self, text, times=1):
        """Reads until it has written this so many times."""
        end = time.monotonic() + 60
        while self.said.count(text) < times:
            if not select.select([self.ours], [], [], max(0, end - time.monotonic()))[0]:
                raise AssertionError(f"{text!r} did not come: {self.said}")
            self.read()

    def read(self):
        # A letter can come in parts, but never half of an answer.
        self.raw = getattr(self, "raw", b"") + os.read(self.ours, 65536)
        self.said = self.raw.decode(errors="replace").replace("\r\n", "\n")

    def type(self, *keys):
        for k in keys:
            os.write(self.ours, k if isinstance(k, bytes) else k.encode())

    def end(self):
        """Waits for its end, and returns its exit code."""
        end = time.monotonic() + 60
        while self.child.poll() is None or select.select([self.ours], [], [], 0)[0]:
            if select.select([self.ours], [], [], 0.05)[0]:
                self.read()
            if time.monotonic() > end:
                raise AssertionError(f"it does not end: {self.said}")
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
