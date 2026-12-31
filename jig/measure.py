"""Numbers for work that is to make something faster or smaller: the same command before and after the change."""

import contextlib
import hashlib
import os
import re
import shlex
import shutil
import statistics
import tempfile
from pathlib import Path

from . import evidence, queue, run
from .project import home, now
from .run import Refused, tail

KIND = "performance"
WORD = "NOT MEASURED"
BY = {
    "time": "seconds",
    "cpu": "seconds of the processor",
    "memory": "MB of memory",
    "output": "the last number that it prints",
}
LEAST = 5
BEGIN, END = "<!-- jig: measured -->", "<!-- jig: end -->"
CLEAR = "It counts only if every run after the change is below every run before it"


def judge(before, after):
    """What two rows of numbers show, of which less is better. Medians alone do not count. Pure."""
    if max(after) < min(before):
        return "less"
    return "more" if min(after) > max(before) else "not clear"


def order(n):
    """Which one runs when, in turns: before, after, after, before, and so on. So what gets slower or faster
    meanwhile, such as the machine, meets both. Pure."""
    return [side for i in range(n) for side in (("before", "after") if i % 2 == 0 else ("after", "before"))]


def _number(value):
    return f"{value:.4g}" if abs(value) < 1000 else f"{value:.0f}"


def _row(name, values):
    return f"| {name} | {_number(statistics.median(values))} | {_number(min(values))} to {_number(max(values))} | {len(values)} |"


def _shows(m):
    change = (
        100 * (statistics.median(m["after"]) / statistics.median(m["before"]) - 1)
        if statistics.median(m["before"])
        else 0
    )
    said = {
        "less": "**Clearly less**: every run after is below every run before",
        "more": "**Clearly more**: every run after is above every run before",
        "not clear": "**Not clear**: the ranges overlap",
    }[judge(m["before"], m["after"])]
    return f"{said}. The median changed by {change:+.0f}%"


def table(m):
    """One measurement for a person. Pure."""
    return "\n".join(
        [
            f"`{m['command']}`, {BY[m['by']]}, at {m['commit'][:8]}. Load {m['load'][0]:.1f} to {m['load'][1]:.1f} on {m['cores']} cores.",
            "",
            "| | Median | Range | Runs |",
            "|---|---|---|---|",
            _row(f"before ({m['names'][0]})", m["before"]),
            _row(f"after ({m['names'][1]})", m["after"]),
            "",
            _shows(m) + ".",
        ]
    )


def _records(project, git):
    """The measurements of the present commit, and those of earlier ones on this branch."""
    found, head = project.state.get("measures", git.branch(), []), git.head()
    return [m for m in found if m["commit"] == head], [m for m in found if m["commit"] != head]


def how(git):
    return f"jig measure {git.folder} --before {git.fork()[:8]} -- COMMAND ..."


def lacks(project, git, kind):
    """What a piece of work of our kind still needs, or None. Of a command that was measured more than once
    for this commit, the last result counts."""
    if kind != KIND:
        return None
    here, _ = _records(project, git)
    last = {(m["command"], m["by"]): m for m in here}.values()
    if any(judge(m["before"], m["after"]) == "less" for m in last):
        return None
    if not last:
        return f"no measurement of this commit: {how(git)}"
    said = "; ".join(
        f"`{m['command']}`: before {_number(min(m['before']))} to {_number(max(m['before']))}, "
        f"after {_number(min(m['after']))} to {_number(max(m['after']))}"
        for m in last
    )
    return f"no measurement shows a gain. {said}. {CLEAR}. Measure what the change is for, or take the change back: {how(git)}"


def with_numbers(project, git, body):
    """The text of a pull request with all measurements of the present commit, also those that show no gain."""
    here, earlier = _records(project, git)
    if not here:
        return body
    parts = [table(m) for m in here]
    bad = sum(judge(m["before"], m["after"]) != "less" for m in earlier)
    if earlier:
        parts.append(
            f"Before the last commit, {len(earlier)} more were made on this branch, and {bad} of them showed no clear gain."
        )
    text = "\n\n".join([BEGIN, "## Measured", *parts, END])
    before, found, after = body.partition(BEGIN)
    rest = after.partition(END)[2] if found else ""
    return f"{before.rstrip()}\n\n{text}\n{rest.lstrip()}"


def _last_number(log):
    found = re.findall(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", tail(log))
    if not found:
        raise Refused(f"{WORD}: the command prints no number:\n{tail(log)}")
    return float(found[-1])


@contextlib.contextmanager
def _sides(project, git, before, after, setup, log, env):
    """The folder and the words for `{}` of each side, and their names."""
    if after:
        files = [Path(before).expanduser().resolve(), Path(after).expanduser().resolve()]
        for f in files:
            if not f.is_file():
                raise Refused(
                    f"{WORD}: {f} is no file. With --after, both are programs, and {{}} in the command stands for them"
                )
        sums = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
        if sums[0] == sums[1]:
            raise Refused(f"{WORD}: before and after are the same program")
        yield (
            {"before": (git.folder, str(files[0])), "after": (git.folder, str(files[1]))},
            [f"{f.name}, {x[:8]}" for f, x in zip(files, sums, strict=True)],
        )
        return
    commit = git.out("rev-parse", "--verify", f"{before}^{{commit}}") if before else git.fork()
    if commit == git.head():
        raise Refused(f"{WORD}: before and after are the same commit")
    top = Path(tempfile.mkdtemp(prefix="jig-"))
    try:
        # Both in a new worktree, so that nothing is built already for only one of them.
        folders = {"before": top / "before", "after": top / "after"}
        for side, folder in folders.items():
            project.git.call("worktree", "add", "-q", "--detach", folder, commit if side == "before" else git.head())
            if setup and run.shell(setup, folder, log, 7200, env) != 0:
                raise Refused(f"{WORD}: the setup failed {side} the change:\n{tail(log)}")
        yield {s: (f, "") for s, f in folders.items()}, [commit[:8], git.head()[:8]]
    finally:
        for folder in (top / "before", top / "after"):
            project.git.call("worktree", "remove", "--force", folder, ok=True)
        shutil.rmtree(top, ignore_errors=True)


def measure(project, folder, command, before="", after="", setup="", times=10, by="time", limit=600, alone=False):
    """Runs a command for both sides in turns, and records all numbers, whatever they show."""
    git = project.at(folder)
    evidence.committed(git)
    if not git.branch():
        raise Refused(f"{WORD}: no branch is checked out, and a measurement belongs to one")
    if not command:
        raise Refused(f"{WORD}: the command is missing: jig measure DIR -- COMMAND ...")
    if times < LEAST:
        raise Refused(f"{WORD}: fewer than {LEAST} runs of each say nothing about the spread")
    if bool(after) != any("{}" in word for word in command):
        raise Refused(
            f"{WORD}: two programs need --before, --after, and {{}} in the command where they belong. Two commits need neither --after nor {{}}"
        )
    log = project.state.folder / "logs" / f"{git.head()[:12]}.measure.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    text = shlex.join(command).replace(str(home()), "~")  # Others read it in the pull request.
    commit, found = git.head(), {"before": [], "after": []}
    with queue.place("measure", project.settings.queue, alone, f"jig measure: {text}") as name:
        # So a queue in the command does not wait for this place.
        env = {queue.INSIDE: name}
        with _sides(project, git, before, after, setup, log, env) as (sides, names):
            load = os.getloadavg()[0]
            # The first run of each only fills the caches.
            for n, side in enumerate(["before", "after", *order(times)]):
                place, program = sides[side]
                code, took, cpu, memory = run.measured(
                    [w.replace("{}", program) for w in command], place, log, limit, env
                )
                if code:
                    why = (
                        f"it did not end in {limit} seconds"
                        if code == -9 and took >= limit
                        else f"it ended with {code}"
                    )
                    raise Refused(f"{WORD}: {side} the change, {why}:\n{tail(log)}")
                if n > 1:
                    found[side].append(
                        {"time": took, "cpu": cpu, "memory": memory}[by] if by != "output" else _last_number(log)
                    )
            load = [load, os.getloadavg()[0]]
    if git.head() != commit or not git.clean():
        raise Refused(f"{WORD}: the files or the commit in {git.folder} changed meanwhile")
    result = {
        "when": now(),
        "commit": commit,
        "command": text,
        "by": by,
        "names": names,
        "load": load,
        "cores": os.cpu_count(),
        **found,
    }
    project.state.put("measures", git.branch(), [*project.state.get("measures", git.branch(), []), result])
    print(table(result))
    print("\nIt is on record, and will stand in the text of the pull request")
