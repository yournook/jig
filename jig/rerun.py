"""Running the failed jobs of CI again, but only after somebody has read why they failed."""

import re

from . import github
from .project import now
from .run import Refused

FAILED = ("failure", "timed_out", "cancelled")
NOTHING_WRONG = ("success", "neutral", "skipped")
WORD = "NOT RUN AGAIN"
AROUND = 40


def readable(log):
    """A log of a job without the times, the colors, and other signs that a terminal would obey. Pure."""
    log = re.sub(r"\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\)|.)", "", log)
    log = re.sub(r"[^\n\t\x20-\x7e\xa0-\U0010ffff]", "", log)
    return re.sub(r"(?m)^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", log)


def around(log):
    """The lines before the first error that the job reports, or else the last ones. Pure."""
    all_lines = log.splitlines()
    at = next((n for n, line in enumerate(all_lines) if line.startswith("##[error]")), len(all_lines) - 1)
    return "\n".join(all_lines[max(0, at + 1 - AROUND) : at + 1])


def _show(project, run, jobs):
    """Prints the end of the log of each failed job, and keeps the whole logs."""
    folder = project.state.folder / "ci"
    folder.mkdir(parents=True, exist_ok=True)
    for j in jobs:
        log = project.github.log(j["id"])
        print(f"== {j['name']} ({j['conclusion']})")
        if log is None:
            print("GitHub has no log of it, so it did not begin, or the log is too old")
            continue
        file = folder / f"{run['id']}-{run['run_attempt']}-{j['id']}.log"
        file.write_text(readable(log))
        print(f"{around(readable(log))}\nall of it: {file}\n")


def rerun(project, number, why="", dry=False):
    """Runs the failed jobs of one run of CI again. The first call, without a reason, shows their logs."""
    run = project.github.run(number)
    if run["status"] != "completed":
        raise Refused(f"{WORD}: the run is still {run['status']}. Wait for all that it finds")
    if run["conclusion"] in NOTHING_WRONG:
        raise Refused(f"{WORD}: nothing in it failed")
    pull = None
    if run["event"] == "pull_request":
        fields = "number,headRefOid,statusCheckRollup"
        pull = next((p for p in project.github.pulls(fields=fields) if p["headRefOid"] == run["head_sha"]), None)
        if not pull:
            raise Refused(f"{WORD}: no open pull request has the commit {run['head_sha'][:8]} as its last one")
        found = github.jobs(pull["statusCheckRollup"], project.settings.ci_ignore)
        running = [n for n, state in found if state == "running"]
        if running:
            raise Refused(f"{WORD}: CI still runs ({', '.join(running[:4])}). Wait for all that it finds")
    jobs = [j for j in project.github.jobs_of(number) if j["conclusion"] in FAILED]
    read = f"{run['id']}-{run['run_attempt']}"
    if not why:
        _show(project, run, jobs)
        project.state.put("logs-shown", read, {"when": now()})
        raise Refused(f"{WORD}: read this first. If the machine was at fault, say how: jig rerun {number} WHY")
    if not project.state.get("logs-shown", read):
        raise Refused(f"{WORD}: nobody has looked at the logs of this attempt: jig rerun {number}")
    if len(why.split()) < 3:
        raise Refused(f"{WORD}: say in a few words why the change is not at fault. `jig rework` shows it later")
    if run["run_attempt"] > 1:
        print(f"NOTE: this was attempt {run['run_attempt']}. Look for a cause: jig way flaky-test")
    names = ", ".join(j["name"] for j in jobs) or "what did not begin"
    if dry:
        print(f"would run again: {names}")
        return
    project.github.call("run", "rerun", str(number), "--failed")
    key = pull["number"] if pull else f"run {number}"
    reasons = project.state.get("reasons", key, [])
    project.state.put("reasons", key, [*reasons, {"when": now(), "why": why, "run": int(number)}])
    print(f"runs again: {names}")
