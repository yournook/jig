"""Looking at the work of several days or hours: what moved, what stands still, and what cost rounds."""

import collections
import re
import time

from . import effects, overlap
from .github import jobs, runs_of
from .nook import CLOSED, DONE
from .patterns import name_matches
from .project import free_gb
from .run import each, together

MINUTES = {"needs_review": 45, "failed": 45, "error": 45, "passed": 150, "open": 120}
EVERY = 60


def late(since, now):
    """What has not moved for longer than it should, of the lines in `since` with their times. Pure."""
    limits = {k: MINUTES.get(m[1]) for k in since if (m := re.fullmatch(r"(?:task|PR) \d+ (\w+)", k))}
    return {k for k, most in limits.items() if most and now - since[k] > 60 * most}


def base_failures(project):
    """The workflows whose last run on the base branch failed, with the number of that run."""
    fields, last = "databaseId,conclusion,name", {}
    for r in project.github.json(
        "run", "list", "--branch", project.settings.base, "--event", "push", "--limit", "20", "--json", fields
    ):
        # The newest one comes first. One that still runs says nothing yet.
        if r["conclusion"]:
            last.setdefault(r["name"], r)
    return [(name, r["databaseId"]) for name, r in last.items() if r["conclusion"] in ("failure", "timed_out")]


def look(project):
    """One line for everything that a lead has to know about now."""
    lines, ignore = set(), project.settings.ci_ignore
    tasks, failures, works = together(
        project.nook.tasks, lambda: base_failures(project), lambda: overlap.in_work(project, "statusCheckRollup")
    )
    for t in tasks:
        if t["state"] not in CLOSED:
            lines.add(f"task {t['id']} {t['state']}")
        if t["state"] not in DONE and not project.state.get("claims", t["branch"]):
            lines.add(f"task {t['id']} began without jig: nobody said what it changes")
    for p in (w.pull for w in works.values() if w.pull):
        lines.add(f"PR {p['number']} open")
        run_of = runs_of(p["statusCheckRollup"])
        for name, state in jobs(p["statusCheckRollup"], ignore):
            if state == "failed":
                lines.add(f"PR {p['number']} failing: {name}" + (f", run {run_of[name]}" if name in run_of else ""))
    for name, run in failures:
        lines.add(f"CI of {project.settings.base} failed: {name}, run {run}")
    for (a, b), files in overlap.pairs(works).items():
        if works[a].refuses and works[b].refuses:
            more = f" and {len(files) - 1} more" if len(files) > 1 else ""
            lines.add(
                f"OVERLAP: {works[a].who.split(' (')[0]} and {works[b].who.split(' (')[0]} change {files[0]}{more}"
            )
    if free_gb(project.clone) < project.settings.min_free_gb:
        lines.add(f"disk low: less than {project.settings.min_free_gb} GB free")
    return lines


def news(old, new):
    """What to say if the lines were `old` and are `new`. Pure."""
    gone = [
        f"{x.removesuffix(' open')} was merged or closed"
        for x in old - new
        if x.startswith("PR ") and x.endswith(" open")
    ]
    return sorted(new - old) + sorted(gone)


def watch(project, once=False):
    """Prints what changes, until it is stopped. It changes nothing."""
    if once:
        print("\n".join(sorted(look(project))) or "nothing is open")
        return
    old, since, told = None, {}, set()
    while True:
        try:
            new, at = look(project), time.time()
            since = {k: since.get(k, at) for k in new}
            told &= new
            for k in sorted(late(since, at) - told):
                print(
                    f"LATE: {k}, and nothing has moved: find out why, and say so if a promise cannot be kept",
                    flush=True,
                )
                told.add(k)
            for line in news(old, new) if old is not None else sorted(new):
                print(line, flush=True)
            old = new
        except Exception as e:  # noqa: BLE001  A watcher that ends without a word is worse than a wrong line.
            print(f"watch failed: {str(e)[:200]}", flush=True)
        time.sleep(EVERY)


def rounds(runs, failed_jobs, ignore=()):
    """How many commits of a pull request CI ran for, and how each of them ended.

    `failed_jobs` gets the ID of a run and names the jobs in it that failed."""
    ends = {}
    for r in runs:
        ends.setdefault(r["head_sha"], []).append(r)
    why = collections.Counter()
    for of_commit in ends.values():
        failed = [r for r in of_commit if r["conclusion"] in ("failure", "timed_out")]
        names = {n for r in failed for n in failed_jobs(r["id"])}
        real = sorted({re.sub(r"\s*\(.*", "", n) for n in names if not name_matches(n, ignore)})
        if real:
            why[" and ".join(real[:3])] += 1
        elif any(r["conclusion"] == "cancelled" for r in of_commit):
            why["replaced by a push"] += 1
        elif failed:
            why["only jobs that do not count"] += 1
        else:
            why["passed"] += 1
    return len(ends), why


def rework(project, count=10):
    """How many rounds of CI the last merged pull requests needed, and why, and which rules had no effect."""
    pulls = project.github.pulls("merged", count, "number,headRefName,createdAt")

    def of(p):
        return rounds(project.github.runs(p["headRefName"]), project.github.failed_jobs, project.settings.ci_ignore)

    total, why = [], collections.Counter()
    for p, (n, w) in each(of, pulls):
        total.append(n)
        why += w
        print(f"#{p['number']}: {n}  " + ", ".join(f"{k} {v}" for k, v in w.items()))
        for r in project.state.get("reasons", p["number"], []):
            print(f"    {'run' if 'run' in r else 'pushed'} again: {r['why']}")
    if not total:
        print("no pull request was merged yet")
        return
    project.state.put("lead", "rework", {"last": max(p["number"] for p in pulls)})
    print(f"{len(total)} pull requests, {sum(total) / len(total):.2f} rounds each, {total.count(1)} with one round")
    print("ends of all rounds: " + ", ".join(f"{k} {v}" for k, v in why.most_common()))
    effects.report(project, pulls, count)


def hot(project, count=30):
    """The files that most of the last merged pull requests changed."""
    pulls = project.github.pulls("merged", count, "number,files")
    if not pulls:
        print("no pull request was merged yet")
        return
    files = collections.Counter(f["path"] for p in pulls for f in p["files"])
    for name, n in files.most_common(20):
        print(f"{100 * n // len(pulls):3}%  {name}")
    print(
        f"of {len(pulls)} pull requests. Work waits for work at a file that many of them change: "
        "see jig way split-module"
    )
