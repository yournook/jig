"""One line for heavy commands of all repositories of a person on this machine: first come, first served.

Each command has a ticket, a file whose lock its process holds until it ends. The kernel lets go of the lock when
the process is gone, however it went, so nobody has to ask whether a number of a process still means the same one.
Of each kind, the first living tickets run, as many as it has slots. So nobody can overtake."""

import contextlib
import fcntl
import json
import os
import secrets
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import run
from .project import home, now
from .run import Refused

INSIDE = "JIG_QUEUE"
LIMIT = 3600
LOOK = 0.3
GRACE = 10


def kinds(cores, gigabytes, own=()):
    """How many commands of each kind run at once: one for each 3 cores and 8 GB, at least one. Pure."""
    slots = max(1, min(cores // 3, gigabytes // 8))
    return {"build": slots, "measure": slots, **dict(own)}


def here(own=()):
    return kinds(os.cpu_count() or 1, os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") >> 30, own)


def turn(tickets, name, slots):
    """Whether it is the turn of a ticket. `tickets` has the living ones in the order in which they came. One
    that is alone waits for all before it, and all after it wait for that one. Pure."""
    names = [t["name"] for t in tickets]
    before, mine = tickets[: names.index(name)], tickets[names.index(name)]
    if mine["alone"] or any(t["alone"] for t in before):
        return not before
    return sum(t["kind"] == mine["kind"] for t in before) < slots


class Line:
    """The tickets, in a folder that belongs to the person."""

    def __init__(self, folder=None):
        self.folder = Path(folder or home(".local", "state", "jig", "queue"))

    @contextlib.contextmanager
    def _still(self):
        """Nobody else comes, goes, or looks meanwhile."""
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.folder / "lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    def _living(self):
        found = []
        for file in sorted(self.folder.glob("*.ticket")):
            with contextlib.suppress(FileNotFoundError), open(file) as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    ticket, runs = f.read().split("\n", 1)
                    found.append({**json.loads(ticket), "runs": runs.strip(), "name": file.stem})
                else:
                    file.unlink(missing_ok=True)
        return found

    def living(self):
        with self._still():
            return self._living()

    @contextlib.contextmanager
    def ticket(self, kind, slots, alone, command, say):
        """Waits for the turn of this process, and holds the place until the end. Inside of a command that has a
        place, there is no second wait, because the two would wait for each other."""
        around = os.environ.get(INSIDE)
        if around and any(t["name"] == around for t in self.living()):
            say("jig queue: this is inside of a command that has a place already, so it does not wait")
            yield around
            return
        with self._still():
            last = max((int(t["name"].split("-")[0]) for t in self._living()), default=0)
            file = self.folder / f"{last + 1:09}-{secrets.token_hex(4)}.ticket"
            held = open(file, "w")
            fcntl.flock(held, fcntl.LOCK_EX)
            mine = {
                "kind": kind,
                "alone": alone,
                "pid": os.getpid(),
                "command": command,
                "folder": os.getcwd(),
                "came": now(),
            }
            print(json.dumps(mine), file=held, flush=True)
        try:
            told = False
            while True:
                with self._still():
                    living = self._living()
                    if turn(living, file.stem, slots):
                        print(now(), file=held, flush=True)  # The second line says since when it runs.
                        break
                if not told:
                    before = next(n for n, t in enumerate(living) if t["name"] == file.stem)
                    say(f"jig queue: waits, with {before} before it. See: jig queue --list")
                    told = True
                time.sleep(LOOK)
            yield file.stem
        finally:
            file.unlink(missing_ok=True)
            held.close()


def _say(text):
    print(text, file=sys.stderr, flush=True)


def show(own=()):
    """Prints who runs and who waits, since when."""
    living = Line().living()
    slots = here(own)
    for kind in [*slots, *sorted({t["kind"] for t in living} - set(slots))]:
        print(f"{kind}: {slots.get(kind, '?')} at once")
        for t in [t for t in living if t["kind"] == kind]:
            state = f"runs since {t['runs']}" if t["runs"] else f"waits since {t['came']}"
            print(
                f"  {state}{', alone' if t['alone'] else ''}  process {t['pid']}  {t['command'][:100]}  in {t['folder']}"
            )


@contextlib.contextmanager
def place(kind, own, alone, command):
    """A place in the line for what is done inside."""
    slots = here(own)
    if kind not in slots:
        raise Refused(
            f"NOT RUN: there is no kind {kind}. There are: {', '.join(slots)}. jig.toml can have more, as [[queue]]"
        )
    try:
        with Line().ticket(kind, slots[kind], alone, command, _say) as name:
            yield name
    except OSError as e:
        raise Refused(
            f"NOT RUN: the queue cannot be used, for example in a sandbox: {e}. Without the queue: {command}"
        ) from e


def queue(command, own=(), kind="build", alone=False, limit=LIMIT):
    """Runs a command when it is its turn, with our input and output. Returns its exit code."""
    text, came = shlex.join(command), time.time()
    if not command:
        raise Refused("NOT RUN: the command is missing: jig queue -- COMMAND ...")
    if limit < 1:
        raise Refused("NOT RUN: --limit has to be 1 second or more")
    with place(kind, own, alone, text) as name:
        waited, before = time.time() - came, os.getloadavg()[0]
        code = _run(command, limit, name)
        _say(f"jig queue: waited {waited:.0f} s, load {before:.1f} before and {os.getloadavg()[0]:.1f} after")
    return code


def _run(command, limit, name):
    """Runs it in a session of its own, so that all that it starts can be stopped. A signal to us goes to all of
    it, and after a while it is stopped if it does not end."""
    state = {"end": time.time() + limit, "child": None, "got": None}

    def passed_on(number, _):
        state["got"] = state["got"] or number
        state["end"] = min(state["end"], time.time() + GRACE)
        if state["child"]:
            run.group(state["child"], number)

    old = {s: signal.signal(s, passed_on) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)}
    try:
        try:
            child = state["child"] = subprocess.Popen(command, env={**os.environ, INSIDE: name}, start_new_session=True)
        except OSError as e:
            _say(f"jig queue: {command[0]} cannot be started: {e.strerror}")
            return 127 if isinstance(e, FileNotFoundError) else 126
        if state["got"]:  # It came between the two lines above.
            run.group(child, state["got"])
        while child.poll() is None:
            if time.time() > state["end"]:
                if not state["got"]:
                    _say(
                        f"jig queue: over the limit of {limit} seconds, so it is stopped. --limit SECONDS gives it more"
                    )
                run.stop(child)
                return 124 if not state["got"] else 128 + state["got"]
            with contextlib.suppress(subprocess.TimeoutExpired):
                child.wait(0.2)
        if state["got"]:  # What it started in the background can have ignored the signal.
            run.stop(child)
        return child.returncode if child.returncode >= 0 else 128 - child.returncode
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)
