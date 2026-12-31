"""Starting other programs, and the one exception with which jig refuses."""

import os
import signal
import subprocess
import sys
import threading
import time
from functools import partial
from pathlib import Path


class Refused(Exception):
    """What jig does not do, with the reason. The command line prints it and ends with 1."""


# How many things `together` does at once. Most of them wait for GitHub.
WORKERS = 8


def together(*acts):
    """Does things that do not depend on each other at once, and gives their results in order. If one is
    refused, all are."""
    if WORKERS == 1 or len(acts) < 2:
        return [act() for act in acts]
    # Most commands do nothing at once, and this import takes a tenth of their time.
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(WORKERS) as pool:
        return [job.result() for job in [pool.submit(act) for act in acts]]


def each(act, items) -> list:
    """Does one thing with each of these items at once, and gives pairs of the item and the result."""
    items = list(items)
    return list(zip(items, together(*(partial(act, item) for item in items)), strict=True))


def read_file(file):
    """The text of a file that somebody named."""
    try:
        return Path(file).read_text()
    except OSError as e:
        raise Refused(f"{file} cannot be read: {e.strerror}") from e


def run(args, cwd=None, ok=False, stdin=None, env=None):
    """Runs a program without a terminal. Unless `ok`, a failure is a refusal with its message."""
    try:
        done = subprocess.run(
            [str(a) for a in args],
            cwd=cwd,
            capture_output=True,
            text=True,
            errors="replace",
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})},
            input=stdin,
            stdin=subprocess.DEVNULL if stdin is None else None,
        )
    except FileNotFoundError as e:
        if cwd and not Path(cwd).is_dir():
            raise Refused(f"{cwd} is not there") from e
        raise Refused(f"the program {args[0]} is not installed") from e
    if done.returncode and not ok:
        said = (done.stderr or done.stdout).strip()[-800:]
        raise Refused(f"{' '.join(str(a) for a in args[:5])} failed: {said}")
    return done


def shell(command, cwd, log, seconds, env=None):
    """Runs a command of the project and writes what it prints into `log`.

    Returns its exit code, or None if the time was over. Then, and if jig itself is
    interrupted, everything that the command has started is stopped too."""
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as out:
        child = subprocess.Popen(
            ["sh", "-c", command],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.STDOUT,
            env={**os.environ, **(env or {})},
            start_new_session=True,
        )
        try:
            return child.wait(seconds)
        except subprocess.TimeoutExpired:
            return None
        finally:
            if child.returncode is None:
                stop(child)


def measured(command, cwd, log, seconds, env=None):
    """Runs a program and returns its exit code, the seconds until it ended, and those of the processor and the
    most memory in MB, both with all that it has started and waited for."""
    with open(log, "wb") as out:
        began = time.perf_counter()
        try:
            child = subprocess.Popen(
                command,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                env={**os.environ, **(env or {})},
                start_new_session=True,
            )
        except OSError as e:
            raise Refused(f"{command[0]} cannot be started: {e.strerror}") from e
        clock = threading.Timer(seconds, group, (child, signal.SIGKILL))
        clock.start()
        try:
            _, status, used = os.wait4(child.pid, 0)
            took = time.perf_counter() - began
            child.returncode = os.waitstatus_to_exitcode(status)
        finally:
            clock.cancel()
            if child.returncode is None:
                stop(child)
    # Linux counts the memory in KB, and macOS in bytes.
    memory = used.ru_maxrss / (1 << 20 if sys.platform == "darwin" else 1 << 10)
    return child.returncode, took, used.ru_utime + used.ru_stime, memory


def group(child, sign):
    """Sends a signal to all processes of a child that was started in a session of its own, and says whether
    there are any. A number below 2 would mean this session or every process, so it is never used."""
    if child.pid < 2:
        return False
    try:
        os.killpg(child.pid, sign)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def stop(child):
    """Stops all processes of such a child, also those that outlive it. They have 5 seconds to end by themselves."""
    group(child, signal.SIGTERM)
    end = time.monotonic() + 5
    while child.poll() is None or group(child, 0):
        if time.monotonic() > end:
            group(child, signal.SIGKILL)
            child.wait()
            return
        time.sleep(0.05)


def tail(log, size=2500):
    """The end of a log, for a person."""
    return Path(log).read_text(errors="replace").strip()[-size:]
