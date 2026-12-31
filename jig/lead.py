"""The commands of the lead around the tasks: beginning work, the goal, and what follows a merge."""

import re
import shlex

from . import overlap, plan, steps, ways
from .install import up_to_date
from .nook import CLOSED, DONE
from .patterns import outside
from .project import free_gb, now
from .run import Refused, read_file
from .settings import GOALS

MAY_WRITE = {"OWNER", "MEMBER", "COLLABORATOR"}


def _room(project, word):
    """Refuses new work while the lead is stopped or the disk is nearly full."""
    stopped = project.state.get("lead", "stop")
    if stopped:
        raise Refused(f"{word}: a person has stopped new work on {stopped['when']}. They end that with: jig stop --off")
    free, least = free_gb(project.clone), project.settings.min_free_gb
    if free < least:
        raise Refused(f"{word}: only {free} GB are free, and {least} have to be")


def _place(project, word, touches, name, allowed=(), onto="", alone=False, made=()):
    """Refuses paths that are none, too wide, outside of those of the branch that the work comes back to, or
    in other work. `made` has the files that the work has already, of which some can be new."""
    s = project.settings
    wrong = overlap.check_paths(touches, sorted({*project.git.tracked(onto), *made}), s.too_wide, s.max_files, alone)
    if wrong:
        raise Refused(f"{word}: {wrong}")
    base = project.state.get("claims", onto, {}) if onto else {}
    whole = base.get("touches") or ()
    outside = [t for t in touches if whole and not any(f"{t.strip('/')}/".startswith(f"{w}/") for w in whole)]
    if outside:
        raise Refused(
            f"{word}: {' '.join(outside[:5])} is outside of what {onto} changes. If that is right: "
            f"jig claim {onto}{' --alone' if base.get('alone') else ''} --touches {shlex.join([*whole, *outside])}"
        )
    works = overlap.in_work(project)
    overlap.refuse(word, touches, works, {name, *allowed} | overlap.kin(works, name, onto), alone)


def _claim(project, branch, touches, **more):
    """Records what a branch changes. What nobody says anew stays, but for `alone`."""
    old = {"kind": "", "onto": "", "issue": None, **project.state.get("claims", branch, {}), "alone": False}
    touches = [t.strip("/") for t in touches]
    project.state.put(
        "claims", branch, {**old, "touches": touches, **{k: v for k, v in more.items() if v}, "when": now()}
    )


def scopes(touches):
    """The paths as patterns for `nook run --scope`, or none if one of them cannot be written so."""
    if any(c in t for t in touches for c in "{\\"):
        return []
    return [t.strip("/").replace("[", "[[]") for t in touches]


def _issue(project, word, issue, after, read):
    """The issue, if work on it may begin."""
    found = project.github.issue(issue)
    if found["state"] != "OPEN":
        raise Refused(f"{word}: the issue is closed")
    if project.settings.require_milestone and not found["milestone"]:
        raise Refused(f"{word}: the issue has no milestone")
    _in_order(project, word, int(issue), after)
    who, what = project.github.author(issue)
    if what not in MAY_WRITE and not read:
        raise Refused(
            f"{word}: {who} wrote the issue, who does not belong to the repository, and an agent will do what it says. "
            "Read all of it, and then give --read"
        )
    return found


def _names_what_goes(project, word, kind, gone, touches, base):
    """Without the names, nobody could say whether all of it is gone."""
    if kind == "remove-feature" and not gone:
        raise Refused(f"{word}: say which names have to be gone from every file, with --gone NAME ...")
    if gone and kind != "remove-feature":
        raise Refused(f"{word}: --gone is for the kind remove-feature")
    if gone and (rest := outside(project.git.with_words(gone, base), touches)):
        more = f" and {len(rest) - 10} more" if len(rest) > 10 else ""
        print(
            f"NOTE: these have one of the names too and stay as they are, because --touches does not name them: {' '.join(rest[:10])}{more}"
        )


def start(project, issue, kind, touches, extra=None, after=(), agent=None, read=False, alone=False, dry=False, gone=()):
    """Starts a task of nook from an issue, in the way for its kind."""
    word = "NOT STARTED"
    project.trusted()
    _names_what_goes(project, word, kind, gone, touches, project.git.upstream)
    project.nook.need(word, plan.command({"kind": kind, "touches": touches, "alone": alone}, project.nook.begin(issue)))
    text = ways.for_task(kind, steps.led(project, kind)) + (f"\n{read_file(extra)}" if extra else "")
    found = _issue(project, word, issue, after, read)
    active = [t for t in project.nook.tasks() if t["state"] not in DONE]
    if len(active) >= project.settings.max_tasks and not after:
        open_ones = ", ".join(f"{t['id']} {t['state']}" for t in active)
        raise Refused(f"{word}: at most {project.settings.max_tasks} tasks may be open, and these are: {open_ones}")
    if not agent and not up_to_date(project):
        raise Refused(f"{word}: the agent {project.agent_name} in ~/.nook/nook.toml is missing or old: jig install")
    with project.state.lock():
        _room(project, word)
        _place(project, word, touches, "", [f"task {t}" for t in after], alone=alone)
        _not_twice(project, word, int(issue), kind, touches)
        if dry:
            print("it could start")
            return
        before = {t["id"] for t in project.nook.tasks()}
        args = ["run", "--issue", str(issue), "--agent", agent or project.agent_name]
        args += [x for t in after for x in ("--after", str(t))]
        args += [x for s in scopes(touches) for x in ("--scope", s)]
        said = project.nook.call(*args, text).stdout.strip()
        new = [t for t in project.nook.tasks() if t["id"] not in before]
        # Somebody else can have made a task at the same moment.
        mine = [t for t in new if (project.nook.task(t["id"])["issue"] or {}).get("number") == int(issue)]
        if len(mine) != 1:
            raise Refused(f"nook said `{said}`, and nobody knows which task that is. Claim its branch: jig claim")
        _forget(project, mine[0]["branch"], "claims")
        _claim(project, mine[0]["branch"], touches, kind=kind, issue=int(issue), alone=alone, gone=list(gone))
    print(f"{found['title']}\n{said}")


def _not_twice(project, word, issue, kind, touches):
    """Refuses an issue that has an open task, also one that was started right before this was stopped."""
    for t in project.nook.tasks():
        if t["state"] not in CLOSED and (project.nook.task(t["id"])["issue"] or {}).get("number") == issue:
            claimed = project.state.get("claims", t["branch"])
            how = (
                ""
                if claimed
                else f". Nobody has said what it changes: jig claim {t['branch']} --kind {kind} --touches {shlex.join(touches)}"
            )
            raise Refused(f"{word}: task {t['id']} works on #{issue} already{how}")
    for branch in own(project):
        if project.state.get("claims", branch).get("issue") == issue:
            raise Refused(f"{word}: {branch} works on #{issue} already")


def _in_order(project, word, issue, after):
    """Refuses an issue that the plan puts behind one that is still open, unless its task waits for another."""
    entry = next((i for i in plan.current(project) if i["number"] == issue), None)
    if not entry or after:
        return
    states = plan.seen(project, [{"number": n} for n in entry["after"]])
    waits = [f"#{n}" for n, i in states.items() if isinstance(i, str) or i["state"] != "CLOSED"]
    if waits:
        raise Refused(
            f"{word}: the plan puts it behind {', '.join(waits)}, which is not closed. `jig next` says what can begin"
        )


def own(project):
    """The claimed branches that have a worktree of `jig work` or one beside those."""
    trees = project.git.worktrees()
    return [b for b in project.state.names("claims") if b in trees and project.worktrees in trees[b].resolve().parents]


def agents(project):
    """The branches on which an agent of the lead can be at work: its pull request is not open yet."""
    claims = {b: project.state.get("claims", b) for b in own(project)}
    return [b for b, c in claims.items() if c.get("onto") and not c.get("by_hand") and not c.get("opened")]


def claim(project, branches, touches=(), onto="", kind="", alone=False, dry=False, gone=()):
    """Says what the work on a branch will change, so that nothing else begins on the same. With `onto`, that
    can be what it has changed there so far."""
    word, trees = "NOT CLAIMED", project.git.worktrees()
    if onto and not project.git.exists(f"refs/heads/{onto}"):
        raise Refused(f"{word}: there is no branch {onto}")
    for branch in branches:
        said = f"{word}: {branch}" if len(branches) > 1 else word
        if (alone or not touches) and branch not in trees:
            raise Refused(f"{said}: no worktree has the branch {branch}")
        if not touches and not onto:
            raise Refused(f"{said}: say what it changes with --touches, or to which branch it comes back with --onto")
        with project.state.lock():
            old = project.state.get("claims", branch, {})
            made = project.part(trees[branch], onto).touched() if branch in trees else ()
            paths = touches or sorted(made)
            if not paths:
                raise Refused(
                    f"{said}: it has changed nothing in {onto} yet, so say what it will change with --touches"
                )
            _place(project, said, paths, branch, onto=onto or _comes_back(project, old), alone=alone, made=made)
            if not dry:
                _claim(
                    project,
                    branch,
                    paths,
                    kind=kind,
                    onto=onto,
                    alone=alone,
                    by_hand=not old or old.get("by_hand"),
                    gone=list(gone),
                )
        print(("it could be claimed" if dry else "claimed") + (f": {branch}" if len(branches) > 1 else ""))


def _comes_back(project, claim):
    """The branch of ours to which the work of a claim comes back, or an empty text."""
    onto = claim.get("onto") or ""
    return onto if project.git.exists(f"refs/heads/{onto}") else ""


def work(project, branch, kind, touches, brief=None, onto="", issue=None, read=False, alone=False, dry=False, gone=()):
    """Makes a worktree for an agent that the lead starts itself, and writes its instructions."""
    word = "NOT MADE"
    project.trusted()
    project.git.call("check-ref-format", "--branch", branch)
    base = onto or project.git.upstream
    folder = project.worktrees / branch
    if project.git.exists(f"refs/heads/{branch}") or folder.exists():
        raise Refused(f"{word}: {branch} is there already")
    if not project.git.exists(base):
        raise Refused(f"{word}: {base} is not there")
    _names_what_goes(project, word, kind, gone, touches, base)
    if not brief and not issue:
        raise Refused(f"{word}: say what there is to do, with --issue N, --brief FILE, or both")
    job = []
    if issue:
        found = _issue(project, word, issue, (), read)
        job = [f"The issue #{issue}: {found['title']}\n\n{found['body']}"]
    text = ways.kickoff(
        folder,
        touches,
        kind,
        "\n\n".join(job + ([read_file(brief)] if brief else [])),
        project.instructions(),
        steps.led(project, kind),
    )
    with project.state.lock():
        _room(project, word)
        mine, most = agents(project), project.settings.max_agents
        if len(mine) >= most:
            raise Refused(f"{word}: at most {most} agents may work at once, and these do: {' '.join(mine)}")
        if issue:
            _not_twice(project, word, issue, kind, touches)
        _place(project, word, touches, branch, onto=onto, alone=alone)
        if dry:
            print("it could begin")
            return
        file = project.state.folder / "kickoffs" / (branch.replace("/", "-") + ".md")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        _forget(project, branch, "claims")
        _claim(project, branch, touches, kind=kind, onto=base, issue=issue, alone=alone, gone=list(gone))
        # The last step: a claim without a worktree holds nothing up, so this can stop anywhere and begin again.
        project.git.call("worktree", "add", "-q", "--no-track", "-b", branch, folder, base)
    print(
        f"made {folder}\nStart an agent {project.person.child}, with exactly this prompt:\n"
        f"Read {file} in full before anything else, and do what it says."
    )


def stop(project, off=False):
    """Keeps the lead from beginning new work, or ends that."""
    if off:
        project.state.remove("lead", "stop")
        print("new work can begin")
    else:
        project.state.put("lead", "stop", {"when": now()})
        print("no new work begins. What runs goes on" + project.nook.only(": `nook project stop` stops that too"))


# The goal: a tracking issue, or a milestone.

ITEM = re.compile(r"^(\s*[-*] \[)([ xX])(\] #)(\d+)\b", re.M)


def items(body):
    """The issues in the list of a tracking issue, with whether each is ticked."""
    return [(int(m[4]), m[2] != " ") for m in ITEM.finditer(body)]


def tick(body, issue):
    """The text of a tracking issue with one issue ticked."""
    return ITEM.sub(lambda m: f"{m[1]}x{m[3]}{m[4]}" if int(m[4]) == int(issue) else m[0], body)


def left(project, goal):
    """The open issues of the goal."""
    if goal["kind"] == "milestone":
        return [i["number"] for i in project.github.open_issues(goal["name"])]
    return [n for n, done in items(project.github.issue(goal["name"])["body"]) if not done]


def goal(project, name=None, none=False):
    """Sets or shows what the work is for, with what is left of it, and what counts in the project."""
    if none:
        project.state.remove("lead", "goal")
    elif name and name.lstrip("#").isdigit():
        i = project.github.issue(name.lstrip("#"))
        label = project.settings.goal_label
        if i["state"] != "OPEN":
            raise Refused("that issue is closed")
        if label and label not in [x["name"] for x in i["labels"]]:
            raise Refused(f"that issue has no label `{label}`, so it is no tracking issue")
        if not label and not items(i["body"]):
            raise Refused("that issue has no list of issues, with a line such as `- [ ] #N` for each")
        project.state.put("lead", "goal", {"kind": "issue", "name": str(i["number"]), "title": i["title"]})
    elif name:
        if not project.github.open_issues(name):
            raise Refused(f"no open issue has the milestone {name}")
        project.state.put("lead", "goal", {"kind": "milestone", "name": name, "title": name})
    _what_counts(project)
    now_set = project.state.get("lead", "goal")
    if now_set:
        rest = left(project, now_set)
        sign = f"#{now_set['name']} " if now_set["kind"] == "issue" else "milestone "
        print(f"goal: {sign}{now_set['title']}\nleft: {_numbers(rest)}")
    else:
        print("goal: none, which is fine for single pieces of work")
    s = project.settings
    active = [t for t in project.nook.tasks() if t["state"] not in DONE]
    tasks = f"tasks: {len(active)} open, at most {s.max_tasks}\nagent: {project.agent_name}"
    merges = s.auto_merge if isinstance(s.auto_merge, bool) else f"only in {', '.join(s.auto_merge)}"
    print(project.nook.only(tasks, f"agents: {len(agents(project))} at work, at most {s.max_agents}"))
    print(
        f"pull requests merge by themselves: { ({True: 'yes', False: 'no'}[merges] if isinstance(merges, bool) else merges) }"
    )


def _what_counts(project):
    file = project.clone / GOALS
    if not file.is_file():
        print(f"what counts: nobody has written it down. `jig init` makes a draft of {GOALS}")
    elif not project.allowed():
        print(f"what counts: {GOALS} is shown once a person has run `jig allow`")
    else:
        print(f"{project.goals() or f'what counts: {GOALS} is still a draft, and agents are not told it'}\n")


def _numbers(left):
    return " ".join(f"#{n}" for n in left) or "nothing. Review the whole before you call it done"


def merged(project, what, dry=False):
    """After a merge: ticks the issue in the goal, brings the base branch of the clone up to date, and removes
    the worktrees of `jig work` that were for it. `what` is the issue, or the branch of the work."""
    claims = {b: project.state.get("claims", b) for b in own(project)}
    if what in claims:
        branches, issue = [what], claims[what].get("issue")
    elif what.lstrip("#").isdigit():
        issue = int(what.lstrip("#"))
        branches = [b for b, c in claims.items() if c.get("issue") == issue]
    else:
        raise Refused(f"{what} is neither the number of an issue nor a branch of `jig work`")
    closed = issue and project.github.issue(issue)["state"] == "CLOSED"
    if issue and not closed and what not in claims:
        raise Refused("the issue is still open")
    aim = project.state.get("lead", "goal")
    if closed and aim and aim["kind"] == "issue":
        _tick_goal(project, aim["name"], issue, dry)
    if aim:
        print(f"left: {_numbers([n for n in left(project, aim) if not closed or n != issue])}")
    base = project.settings.base
    if project.git.branch() != base:
        print(f"the clone has another branch than {base} checked out, so it stays as it is")
    elif dry:
        print(f"would bring {base} of the clone up to date")
    else:
        done = project.git.call("pull", "-q", "--ff-only", "origin", base, ok=True)
        print(done.stderr.strip() if done.returncode else f"the clone has {project.git.out('log', '--oneline', '-1')}")
    arrived = landed(last_merged(project)) if branches else ()
    for branch in branches:
        _clear(project, branch, arrived, dry)
    trees = project.git.worktrees()
    gone = [b for b in project.state.names("claims") if b not in trees and not project.git.exists(f"refs/heads/{b}")]
    for branch in [] if dry else gone:
        _forget(project, branch, "claims")


def _tick_goal(project, aim, issue, dry):
    """Ticks an issue in the tracking issue on GitHub."""
    body = project.github.issue(aim)["body"]
    new = tick(body, issue)
    if new == body:
        print(f"#{issue} was ticked already or is not in the list")
    elif dry:
        print(f"would tick #{issue} in #{aim}")
    else:
        file = project.state.folder / "goal.md"
        file.write_text(new)
        project.github.call("issue", "edit", aim, "--body-file", str(file))
        print(f"ticked #{issue} in #{aim}")


def _forget(project, branch, *more):
    """Takes out what is on record about a branch, so that a later one with its name begins anew."""
    for kind in ("reviews", "measures", *more):
        project.state.remove(kind, branch)


def last_merged(project):
    """The last merged pull requests, the newest first."""
    return project.github.pulls("merged", 100, "number,headRefName,headRefOid")


def landed(pulls):
    """The branches of merged pull requests, each with the commit that was merged. Pure."""
    return {(p["headRefName"], p["headRefOid"]) for p in pulls}


def _clear(project, branch, arrived, dry):
    """Removes the worktree and the branch of merged work, but only if all of it was merged."""
    git = project.at(project.git.worktrees()[branch])
    if not git.clean():
        print(f"{git.folder} stays: something in it is not committed")
    elif (branch, git.head()) not in arrived:
        print(f"{git.folder} stays: no merged pull request has its last commit")
    elif dry:
        print(f"would remove {git.folder} and the branch {branch}")
    else:
        project.git.call("worktree", "remove", git.folder)
        project.git.call("branch", "-q", "-D", branch)
        print(f"removed {git.folder} and the branch {branch}")
