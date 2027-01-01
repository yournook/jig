"""What comes next. The way of a piece of work is a function of what can be seen of it, and not of what
somebody remembers. `step` decides on plain values, and the rest looks."""

from dataclasses import dataclass, replace
from pathlib import Path

from . import evidence, github, kinds, lead, measure, overlap, plan, review, ship, watch
from .nook import CLOSED, DONE, PASSED, PUSH_FAILED, STATES
from .run import Refused, each, together

NOW, PERSON, WAIT, UNKNOWN = "NOW", "PERSON", "WAIT", "UNKNOWN"
# What comes first, if several things can be done.
ORDER = (
    "unknown",
    "base",
    "start",
    "ci",
    "tick",
    "merge",
    "person",
    "ship",
    "proof",
    "correct",
    "take",
    "learn",
    "wait",
)
AT_WORK = {"waiting", "queued", "preparing", "running", "verifying"}


@dataclass(frozen=True)
class Seen:
    """What can be seen of one piece of open work."""

    name: str
    folder: str = ""
    branch: str = ""
    base: str = "origin/main"
    task: int | None = None
    state: str = ""
    gates_failed: tuple = ()
    gates_on_tip: bool = True
    left_to_nook: bool = False  # It passed there, and the settings ask for nothing of jig.
    needs: tuple = ()  # Why it needs somebody all the same, as pairs of a kind and a text of nook.
    onto: str = ""  # The branch to which the work of an agent comes back.
    parts: tuple = ()  # The agents whose work comes back to this one.
    landed: bool = False  # Its last commit was merged.
    changed: bool = True
    clean: bool = True
    behind: bool = False
    agree: tuple = ()  # What only a person can agree to.
    lacks: tuple = ()  # What has to be on record and is not, each as a command.
    found_real: bool = False  # The last review found something, and it is not corrected yet.
    question: bool = False  # A finding waits for the person.
    suggested: bool = False  # The lead has prepared a decision for the person.
    pull: int | None = None
    pull_on_tip: bool = True
    ci: str = "passed"  # Or `running` or `failed`.
    runs: tuple = ()  # The runs of CI that failed.
    logs_read: bool = False
    conflicts: bool = False
    changes_asked: bool = False
    merges_itself: bool = False


@dataclass(frozen=True)
class Step:
    """The next thing to do about a piece of work: who, why, and the commands. More than one command can
    run at the same time."""

    who: str
    rank: str
    why: str
    commands: tuple = ()


def step(s):
    """The next step for a piece of work. Pure, and total: what it does not know, it says."""
    if s.task is not None:
        if s.state in AT_WORK:
            return Step(WAIT, "wait", f"nook has it, and it is {s.state}")
        if s.state in ("failed", "error"):
            if s.gates_failed:
                return Step(NOW, "correct", f"gates failed: {', '.join(s.gates_failed)}", (f"nook task fix {s.task}",))
            return Step(NOW, "correct", f"it ended with {s.state}, and nook says why", (f"nook status {s.task}",))
        if s.state not in ("needs_review", "passed"):
            return Step(UNKNOWN, "unknown", f"jig does not know the state {s.state}", (f"nook status {s.task}",))
    if not s.folder:
        if s.pull:
            return _pull(s)
        return Step(UNKNOWN, "unknown", "its worktree is not there", ("git worktree list",))
    if s.onto:
        if not s.changed:
            return Step(WAIT, "wait", f"its agent has changed nothing yet. It comes back to {s.onto}")
        return Step(NOW, "take", "once its agent has ended, read the diff", (f'jig take {s.branch} "MESSAGE"',))
    if s.parts:
        return Step(WAIT, "wait", f"these come back to it first: {', '.join(s.parts)}")
    if s.landed and s.clean:
        return Step(NOW, "tick", "it is merged, and its worktree is still here", (f"jig merged {s.branch}",))
    if not s.changed:
        return Step(WAIT, "wait", "nothing is changed in it yet")
    if s.pull and s.pull_on_tip and s.clean:
        return _pull(s)
    return _towards_pull(s)


def _towards_pull(s):
    if not s.clean:
        return Step(NOW, "proof", "something is not committed", (f"git -C {s.folder} status --short",))
    if s.left_to_nook:
        if s.gates_on_tip:
            look = f"nook status {s.task}"
            if rest := [text for kind, text in s.needs if kind != PUSH_FAILED]:
                return Step(PERSON, "person", f"it passed, and nook needs somebody: {'; '.join(rest)}", (look,))
            if s.needs:
                why = (
                    f"it passed, and nook could not push it and does not try again. Why: `{look}`. Once that is solved"
                )
                return Step(NOW, "ship", why, (f"nook task pr {s.task}",))
            return Step(WAIT, "wait", "it passed, and nook pushes it by itself")
        s = replace(s, agree=(), suggested=False, found_real=False, behind=False, lacks=())
    if s.agree:
        return Step(PERSON, "person", f"only a person can agree to this: {', '.join(s.agree)}", ("jig agree",))
    if s.suggested:
        return Step(PERSON, "person", "only a person can decide this, and a suggestion is ready", ("jig decide",))
    if s.found_real:
        send = f'nook task resume {s.task} "$(cat FILE)"' if s.task else f"jig review {s.folder} FILE"
        why = "the review found something real" + (
            ": send all of it at once" if s.task else ": correct it, commit it, and record the next round"
        )
        return Step(NOW, "correct", why, (send,))
    if s.behind:
        return Step(NOW, "proof", f"{s.base} is not merged in", (f"git -C {s.folder} merge --no-edit {s.base}",))
    if s.lacks:
        return Step(NOW, "proof", "this is not on record yet. Do all of it at once, and answer together", s.lacks)
    if s.task and not s.gates_on_tip:
        return Step(NOW, "proof", "the gates have not checked the last commit", (f"nook task recheck {s.task} --yes",))
    if s.pull and s.ci == "running":
        return Step(WAIT, "wait", f"CI still runs for an older commit in #{s.pull}, and a push now throws that away")
    if s.pull and not (s.ci == "failed" or s.conflicts or s.changes_asked):
        return Step(
            UNKNOWN,
            "unknown",
            f"nothing is wrong with #{s.pull}, but there are newer commits here. They belong into another pull request",
            (f"git -C {s.folder} log --oneline {s.base}..HEAD",),
        )
    if s.task:
        return Step(NOW, "ship", "everything is on record", (f"jig ship {s.task} FILE",))
    if s.pull:
        return Step(NOW, "ship", "the correction is complete", (f'jig push {s.folder} {s.branch} "WHY"',))
    return Step(NOW, "ship", "everything is on record", (f'jig open {s.folder} {s.branch} "TITLE" FILE',))


def _pull(s):
    """The next step for an open pull request that has the last commit."""
    if s.ci == "running":
        return Step(WAIT, "wait", f"CI runs for #{s.pull}")
    if s.conflicts:
        where = f"git -C {s.folder} merge --no-edit {s.base}" if s.folder else "jig way merge-conflict"
        return Step(NOW, "ci", f"#{s.pull} conflicts with its base", (where,))
    if s.ci == "failed":
        if s.runs and not s.logs_read:
            return Step(NOW, "ci", f"CI failed for #{s.pull}. Read why", tuple(f"jig rerun {r}" for r in s.runs))
        if not s.runs:
            return Step(
                NOW, "ci", f"a check outside of GitHub Actions failed for #{s.pull}", (f"gh pr checks {s.pull}",)
            )
        machine = f'If the machine was at fault: jig rerun {s.runs[0]} "WHY"'
        if s.task:
            return Step(NOW, "ci", f"CI failed for #{s.pull}. {machine}. Otherwise", (f"nook task fix {s.task}",))
        return Step(
            NOW, "ci", f"CI failed for #{s.pull}. {machine}. Otherwise correct it, by this", ("jig way failed-ci",)
        )
    if s.changes_asked:
        return Step(NOW, "ci", f"somebody asked for changes in #{s.pull}", (f"gh pr view {s.pull} --comments",))
    if s.question:
        return Step(
            PERSON,
            "person",
            f"a finding waits for a decision before #{s.pull} is merged",
            ("jig decide",) if s.folder else (),
        )
    if s.merges_itself:
        return Step(WAIT, "wait", f"#{s.pull} merges by itself")
    return Step(PERSON, "merge", f"#{s.pull} can be merged", (f"gh pr view {s.pull} --web",))


def _of_pull(project, pull):
    """What the pull request says, as fields of `Seen`."""
    found = pull["statusCheckRollup"]
    states = github.jobs(found, project.settings.ci_ignore)
    of, failed = github.runs_of(found), [n for n, state in states if state == "failed"]
    runs = tuple(sorted({of[n] for n in failed if n in of}))
    ci = "running" if any(state == "running" for _, state in states) else "failed" if failed else "passed"
    shown = project.state.names("logs-shown")
    return {
        "pull": pull["number"],
        "ci": ci,
        "runs": runs,
        "logs_read": bool(runs) and all(_read_last(project, r, shown) for r in runs) if ci == "failed" else False,
        "conflicts": pull["mergeable"] == "CONFLICTING",
        "changes_asked": pull["reviewDecision"] == "CHANGES_REQUESTED",
        "merges_itself": bool(pull.get("autoMergeRequest")),
    }


def _read_last(project, run, shown):
    """Whether somebody has seen the logs of the last attempt of a run."""
    return any(s.startswith(f"{run}-") for s in shown) and f"{run}-{project.github.run(run)['run_attempt']}" in shown


def _of_tree(project, folder, tip):
    """What a worktree says, as fields of `Seen`. `tip` is the commit of its pull request."""
    git = project.part(folder)
    branch, files = git.branch(), git.touched()
    found = {
        "folder": str(git.folder),
        "branch": branch,
        "base": git.upstream,
        "changed": bool(files),
        "clean": git.clean(),
    }
    found["pull_on_tip"] = tip == git.head()
    if git.upstream != project.git.upstream:
        return {**found, "onto": git.upstream.removeprefix("refs/heads/")}
    if not files or not found["clean"]:
        return found
    # The identity is remembered, and most of what follows asks for it.
    added, _ = together(git.added, git.patch_id)
    kind = kinds.of(project, branch)
    lacks = [(e, git.folder) for e, has in evidence.needed(project, git, files, added, kind) if not has]
    commands = [_how(e, where, review.how(project, git)) for e, where in lacks if not e.person]
    if ship.lacks_test(project, git, kind, added):
        commands.append(
            f"{ship.NO_TEST.replace('DIR', str(git.folder))}, or better: add the test that failed before the correction"
        )
    if measure.lacks(project, git, kind):
        commands.append(measure.how(git))
    return {
        **found,
        "behind": not git.ancestor(git.upstream, "HEAD"),
        "agree": tuple(e.name for e, _ in lacks if e.person),
        "lacks": tuple(commands),
        "found_real": any(e.name == review.NAME and not e.command for e, _ in lacks)
        and review.found_real(project, git),
        "question": bool(review.questions(project, branch)),
        "suggested": bool(review.suggestion(project, git)),
    }


def _how(e, folder, reviewing):
    """How to bring one piece of evidence."""
    if e.command:
        return f"jig evidence {e.name} {folder}" + (f"   # first: {e.how}" if e.how else "")
    if e.name == review.NAME:
        return reviewing.replace("DIR", str(folder)) + (f"   # first: {e.how}" if e.how else "")
    return f'jig note {e.name} {folder} "TEXT"' + (f"   # first: {e.how}" if e.how else "")


def _see(project, name, work, landed=()):
    """One piece of work with everything that `step` looks at. `landed` has the branches that were merged."""
    s = Seen(name)
    if name.startswith("task "):
        t = project.nook.task(int(name[5:]))
        last = {c["name"]: c for c in t["checks"]}  # The last run of each gate counts.
        s = replace(
            s,
            task=t["id"],
            state=t["state"],
            branch=t["branch"],
            gates_failed=tuple(n for n, c in last.items() if c["outcome"] != PASSED and c["commit"] == t["commit"]),
        )
        if t["state"] in AT_WORK or t["state"] not in STATES:
            return s
        if project.settings.passed_in_nook and t["state"] == PASSED:
            result = project.nook.result(t["id"])
            s = replace(s, left_to_nook=not project.began(t["branch"], result["agents"]), needs=result["needs"])
        if work.folder:
            s = replace(s, gates_on_tip=project.at(work.folder).head() == t["commit"])
    if work.pull:
        s = replace(s, **_of_pull(project, work.pull))
    if work.folder:
        s = replace(s, **_of_tree(project, work.folder, work.pull and work.pull["headRefOid"]))
        s = replace(s, landed=(s.branch, project.at(work.folder).head()) in landed)
    return s


def look(project, only=""):
    """Every piece of open work with its next step, and what comes next for the project, sorted. It fetches."""
    aim = project.state.get("lead", "goal")
    # Nothing here depends on another one, and each takes GitHub about half a second.
    works, merged, failures, left = together(
        lambda: overlap.in_work(project, "statusCheckRollup,mergeable,reviewDecision,autoMergeRequest", fetch=True),
        lambda: lead.last_merged(project),
        lambda: [] if only else watch.base_failures(project),
        lambda: lead.left(project, aim) if aim and not only else [],
    )
    landed = lead.landed(merged)
    onto = {}
    for name, w in works.items():
        if w.onto and w.onto != project.git.upstream:
            onto.setdefault(w.onto, []).append(name)
    if only:
        works = _only(project, works, only)

    def next_of(name):
        try:
            # nook looks after the worktrees of its tasks itself.
            s = _see(project, name, works[name], landed if not name.startswith("task ") else ())
            return step(replace(s, parts=tuple(onto.get(s.branch, ()))))
        except Refused as e:
            return Step(UNKNOWN, "unknown", f"it could not be looked at: {' '.join(str(e).split())[:200]}")

    found = each(next_of, [name for name, w in works.items() if w.refuses or only])
    if not only:
        found += [
            ("the project", s)
            for s in _project(project, works, failures, aim, left, [p["number"] for p in merged[:10]])
        ]
    return sorted(found, key=lambda it: ORDER.index(it[1].rank))


def _only(project, works, only):
    """The one piece of work with this name, number, branch, or folder. It can also be a worktree elsewhere."""
    folder = str(Path(only).resolve())
    for name, w in works.items():
        if (
            only in (name, name[5:] if name.startswith("task ") else name.removeprefix("#"))
            or w.folder
            and str(w.folder.resolve()) == folder
        ):
            return {name: w}
    for branch, tree in project.git.worktrees().items():
        if branch != project.settings.base and (only == branch or str(tree.resolve()) == folder):
            task = next((n for n, w in works.items() if w.folder == tree), None)
            return {task: works[task]} if task else {branch: overlap.Work(f"the worktree {branch}", folder=tree)}
    raise Refused(f"no open work is {only}. `jig next` shows all of it")


def _project(project, works, failures, aim, left, merged):
    """What comes next that belongs to no open work: `failures` on the base branch, `left` of the goal `aim`, and the
    numbers of the last `merged` pull requests."""
    base = project.settings.base
    for name, run in failures:
        yield Step(
            NOW,
            "base",
            f"CI of {base} failed in {name}. Everything is built on that, so it comes before all other work",
            (f"jig rerun {run}",),
        )
    claims = {b: project.state.get("claims", b, {}) for b in project.state.names("claims")}
    tasks = project.nook.tasks()
    open_ = {t["branch"] for t in tasks if t["state"] not in CLOSED}
    trees = {w.folder and project.at(w.folder).branch() for w in works.values()}
    here = {c["issue"] for b, c in claims.items() if c.get("issue") and b in open_ | trees}
    for n in sorted({c["issue"] for c in claims.values() if c.get("issue")} & set(left) - here):
        if aim["kind"] == "issue" and project.github.issue(n)["state"] == "CLOSED":
            yield Step(NOW, "tick", f"#{n} is closed, and the goal does not say so yet", (f"jig merged {n}",))
    yield from _slots(project, tasks, works, here, left)
    if len(merged) == 10 and min(merged) > project.state.get("lead", "rework", {"last": 0})["last"]:
        yield Step(
            NOW,
            "learn",
            "ten pull requests were merged since somebody looked at what was done twice",
            ("jig rework 10",),
        )


def _slots(project, tasks, works, here, left):
    """What to begin if there is room for another task."""
    what, most, taken = "tasks", project.settings.max_tasks, sum(t["state"] not in DONE for t in tasks)
    if project.nook.absent:
        what, most, taken = "agents", project.settings.max_agents, len(lead.agents(project))
    free = most - taken
    if free <= 0:
        yield Step(WAIT, "wait", f"all {most} places for {what} are taken")
        return
    if project.state.get("lead", "stop"):
        yield Step(PERSON, "person", "a person has stopped new work, and ends that with this", ("jig stop --off",))
        return
    issues = plan.current(project)
    known = plan.seen(project, issues)
    for n in sorted(n for n, i in known.items() if isinstance(i, str)):
        yield Step(UNKNOWN, "unknown", f"#{n} is in the plan, and GitHub does not give it: {known[n]}")
    closed = {n for n, i in known.items() if not isinstance(i, str) and i["state"] == "CLOSED"}
    waits = here | {n for n, i in known.items() if isinstance(i, str)}
    begin = []
    for i in plan.ready(issues, closed, waits):
        against = [text for text, refuses in overlap.against(i["touches"], works) if refuses]
        if i.get("alone"):
            against = [f"it has to be alone, and {w.who} is under way" for w in works.values() if w.refuses]
        if against:
            yield Step(WAIT, "wait", f"#{i['number']} is next in the plan, but {against[0]}")
        else:
            begin.append(i)
    for i in begin[:free]:
        yield Step(
            NOW,
            "start",
            f"a place is free, and #{i['number']} can begin: {known[i['number']]['title']}",
            (plan.command(i, project.nook.begin(i["number"])),),
        )
    rest = [n for n in left if n not in known and n not in here]
    if not begin and rest:
        yield Step(
            NOW, "start", f"a place is free, and no plan has {' '.join(f'#{n}' for n in rest[:10])}", ("jig plan FILE",)
        )


def show(project, only=""):
    """Prints the next step for all open work, or for one piece of it. It fetches, and changes nothing else."""
    project.trusted()
    found = look(project, only)
    for name, s in found:
        print(f"{s.who:7}  {name}: {s.why}")
        for c in s.commands:
            print(f"         {c}")
    if not found:
        print("nothing is open, and nothing is planned")
