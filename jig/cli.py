"""The command line. Each command says in its help what it changes."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from . import (
    conflicts,
    evidence,
    init,
    install,
    lead,
    measure,
    next,
    plan,
    project,
    queue,
    rerun,
    review,
    ship,
    take,
    watch,
    ways,
)
from .run import Refused, each, read_file

IN_A_TASK = {"step", "way", "ways", "queue", "pre-push", "pre-commit"}
ABOUT = """\
jig: leads the work of agents on a repository, from a plan to merged pull requests, with commands that
refuse what is not ready. It works with any agent. With nook, it also starts and ships the tasks of nook.

An agent      step  ways  way  queue
What is next  next  plan  goal
Beginning     start  work  claim  take  stop
Evidence      review  decide  evidence  agree  note  measure  check
Pull request  ship  open  push  rerun
Watching      watch  conflicts  hot  rework
After a merge merged
Setting up    init  allow  install  uninstall  guide  rules  test

Begin with `jig guide`. `jig COMMAND --help` says what a command changes. A command that has
nothing to say about that changes nothing outside of its own records."""


def tests():
    """Runs the tests of jig itself, in temporary folders, each in a process of its own, so that none waits for
    another one."""
    import unittest

    folder = ways.ROOT / "tests"
    loader = unittest.TestLoader()

    def names(suite):
        for t in suite:
            yield from names(t) if isinstance(t, unittest.TestSuite) else [t.id()]

    # Those that try every order take the longest, so they begin first.
    found = sorted(names(loader.discover(str(folder))), key=lambda name: "_orders_" not in name)
    if loader.errors:
        raise Refused("\n".join(map(str, loader.errors)))

    def run(name):
        command = [sys.executable, "-B", "-m", "unittest", name]
        return subprocess.run(command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    ends = each(run, found)
    failed = [(name, done.stdout.strip()) for name, done in ends if done.returncode]
    for name, said in failed:
        print(f"{name}\n{said}\n")
    skipped = [name for name, done in ends if "skipped=" in done.stdout]
    for name in skipped:
        print(f"skipped: {name}")
    print(f"{len(ends)} tests: {len(failed)} failed, {len(skipped)} skipped")
    return bool(failed)


# Options that more than one command has, each with what argparse needs to know.
READ = ("--read", {"action": "store_true", "help": "you have read an issue of a stranger"})
KINDS = {"choices": ways.names(), "metavar": "KIND", "help": "a way of `jig ways`"}
TOUCHES = ("--touches", {"nargs": "+", "required": True, "metavar": "PATH", "help": "what the work will change"})
GONE = (
    "--gone",
    {
        "nargs": "+",
        "default": [],
        "metavar": "NAME",
        "help": "for remove-feature: words that may be in no file at the end",
    },
)
ALONE = (
    "--alone",
    {
        "action": "store_true",
        "help": "paths of any width, only while no other work is under way. Until it ends, nothing else begins",
    },
)
FOLDER = ("dir", {"help": "the worktree with the change"})
WAITING = ("dir", {"nargs": "?", "help": "the worktree with the change, if it is not the one that waits for you"})
MILESTONE = ("--milestone", {"help": "instead of that of the issue that the text closes"})


def _for_agents(command):
    """What an agent with a job runs."""
    command(
        "step",
        "Names the one thing that comes next in a worktree, until it says DONE. For the agent that implements it. It judges "
        "by the files and by the tests that it runs, also with the code as it was before, and not by what anybody says.",
        lambda p, a: ship.step(p, a.dir),
        ("dir", {"nargs": "?", "default": "."}),
        where="dir",
    )
    command("ways", "Lists the ways to deal with particular kinds of work.", lambda p, a: print(ways.listing()))
    command("way", "Prints one of these ways.", lambda p, a: print(ways.way(a.name)), ("name", {}))


def _beginning(command):
    """What comes next, and the beginning and the end of work."""
    command(
        "next",
        "Says for each piece of open work what comes next and with which command, and what can begin if a place is free. "
        "The same state always gives the same answer. It fetches from origin.",
        lambda p, a: next.show(p, a.what),
        ("what", {"nargs": "?", "default": "", "help": "only this: a task, a branch, #N, or a worktree"}),
    )
    command(
        "plan",
        "Checks a file with the issues of a plan and keeps it, or shows the plan that is there. It refuses two issues that "
        "change the same place and may run at the same time.",
        lambda p, a: plan.plan(
            p, a.file, a.off, lead.left(p, p.state.get("lead", "goal")) if p.state.get("lead", "goal") else ()
        ),
        ("file", {"nargs": "?", "help": "TOML with an [[issue]] for each: number, kind, touches, after, alone"}),
        ("--off", {"action": "store_true", "help": "forget the plan"}),
    )
    command(
        "start",
        "Starts a task of nook from an issue. It creates the task, whose agent begins at once. Without nook, see `jig work`.",
        lambda p, a: lead.start(
            p,
            a.issue,
            a.kind,
            a.touches,
            extra=a.extra,
            after=a.after,
            agent=a.agent,
            read=a.read,
            alone=a.alone,
            dry=a.dry,
            gone=a.gone,
        ),
        ("issue", {"type": int}),
        ("--kind", {**KINDS, "required": True}),
        TOUCHES,
        ("--extra", {"metavar": "FILE", "help": "more instructions, only for this task"}),
        ("--after", {"action": "append", "default": [], "metavar": "TASK", "help": "begin after this task"}),
        ("--agent", {"help": "another agent of nook.toml"}),
        GONE,
        READ,
        ALONE,
        dry=True,
    )
    command(
        "work",
        "Makes a worktree and a branch for any agent, which you start yourself, and writes its instructions. "
        "The job is an issue, a file, or both.",
        lambda p, a: lead.work(
            p,
            a.branch,
            a.kind,
            a.touches,
            brief=a.brief,
            onto=a.onto,
            issue=a.issue,
            read=a.read,
            alone=a.alone,
            dry=a.dry,
            gone=a.gone,
        ),
        ("branch", {}),
        ("--kind", {**KINDS, "required": True}),
        TOUCHES,
        ("--issue", {"type": int, "metavar": "N", "help": "the issue that the agent has to do"}),
        ("--brief", {"metavar": "FILE", "help": "what the agent has to do, or what the issue does not say"}),
        ("--onto", {"default": "", "metavar": "BRANCH", "help": "begin at this branch and come back to it"}),
        GONE,
        READ,
        ALONE,
        dry=True,
    )
    command(
        "take",
        "Takes in the work of an agent that `jig work --onto` began: it checks and commits it, merges it into that branch, "
        "and removes the worktree and the branch once all of it has arrived. It can be called again after a stop.",
        lambda p, a: take.take(p, a.branch, a.message, dry=a.dry, no_test=a.no_test),
        ("branch", {}),
        ("message", {"nargs": "?", "default": "", "help": "for the commit, if it is not committed yet"}),
        (
            "--no-test",
            {
                "default": "",
                "metavar": "WHY",
                "help": "the change is right, and no test can show it. Tests that are there still have to pass",
            },
        ),
        dry=True,
    )
    command(
        "claim",
        "Says what the work on a branch that is there will change. With --onto, that has to be inside of what the other "
        "branch claims, and only what differs from that branch counts.",
        lambda p, a: lead.claim(
            p, a.branch, a.touches, onto=a.onto, kind=a.kind or "", alone=a.alone, dry=a.dry, gone=a.gone
        ),
        ("branch", {"nargs": "+"}),
        (
            "--touches",
            {
                **TOUCHES[1],
                "required": False,
                "default": (),
                "help": "what the work will change. With --onto, it can be left out, and is then what has changed so far",
            },
        ),
        ("--onto", {"default": "", "metavar": "BRANCH", "help": "the branch to which it comes back"}),
        ("--kind", KINDS),
        GONE,
        ALONE,
        dry=True,
    )
    command(
        "stop",
        "Keeps `start` and `work` from beginning anything, until `--off`.",
        lambda p, a: lead.stop(p, a.off),
        ("--off", {"action": "store_true"}),
    )
    command(
        "goal",
        "Shows what counts in the project, what the work is for, and what is left, or sets that to a tracking issue or a milestone.",
        lambda p, a: lead.goal(p, a.goal, a.none),
        ("goal", {"nargs": "?", "help": "the number of an issue, or the title of a milestone"}),
        ("--none", {"action": "store_true", "help": "work without a goal"}),
    )


def _decide(p, a):
    """The lead prepares a decision, and a person decides."""
    if not a.suggest and a.because is None:
        review.decide(p, a.dir)
    elif a.suggest and a.because is not None and a.dir:
        review.suggest(p, a.dir, a.suggest, a.because)
    else:
        raise Refused("NOT SUGGESTED: it needs all of this: jig decide DIR --suggest round|good --because WHY")


def _proof(command):
    """What has to be there before a pull request."""
    command(
        "review",
        "Records one round of a review: what was looked at, and an answer to each finding. It refuses a finding "
        "without an answer, one that is called real without a way to see it, and a third round. After that, it takes only small "
        "corrections of what is open, which are no round. "
        "`jig way review-findings` has the form of FILE.",
        lambda p, a: review.review(p, a.dir, Path(a.file)),
        FOLDER,
        ("file", {"help": "the findings with their answers"}),
        where="dir",
    )
    command(
        "decide",
        "Asks you, in a terminal, about a change whose rounds are used up or about a finding that nobody could show: "
        "one more round, or good enough as it is. You choose from a list. Without DIR, it is about the change that waits "
        "for you. With --suggest, which is for the lead, it asks and decides nothing, and only keeps the suggestion for you.",
        _decide,
        WAITING,
        ("--suggest", {"choices": list(review.WHAT), "help": "for the lead: what you would do"}),
        ("--because", {"metavar": "WHY", "help": "for the lead: your reason, which the person reads"}),
        where="dir",
    )
    command(
        "evidence",
        "Runs the command for a piece of evidence in a worktree, and records it if it ends with 0. "
        "The command comes from jig.toml and can do whatever you can.",
        lambda p, a: evidence.collect(p, a.dir, a.name, a.args, a.dry),
        ("name", {}),
        FOLDER,
        ("args", {"nargs": "*", "help": "more arguments for the command, after --"}),
        dry=True,
        where="dir",
    )
    command(
        "agree",
        "Shows you, in a terminal, what a change makes of the files of a piece of evidence with `person = true`, such as "
        "the screens, and asks whether you want that. An agent cannot. Commit only those files first, and nobody builds "
        "what you do not want. Without NAME and DIR, it is about what waits for you.",
        lambda p, a: evidence.agree(p, a.dir, a.name),
        ("name", {"nargs": "?", "default": ""}),
        WAITING,
        where="dir",
    )
    command(
        "note",
        "Records a piece of evidence that has no command and is no review, in words.",
        lambda p, a: evidence.note(p, a.dir, a.name, a.text),
        ("name", {}),
        FOLDER,
        ("text", {}),
        where="dir",
    )
    command(
        "measure",
        "Runs COMMAND before and after the change in turns, and records all numbers, also if they show no gain. A pull "
        "request of the kind `performance` needs that for its last commit, and gets the numbers into its text. "
        f"Less is better. {measure.CLEAR}. For two commits, it makes a temporary worktree of each. For two programs, "
        "{} in COMMAND stands for them.",
        lambda p, a: measure.measure(
            p,
            a.dir,
            a.command,
            before=a.before,
            after=a.after,
            setup=a.setup,
            times=a.times,
            by=a.by,
            limit=a.limit,
            alone=a.alone,
        ),
        FOLDER,
        (
            "--before",
            {
                "default": "",
                "metavar": "COMMIT|PROGRAM",
                "help": "without it, the commit at which the work left the base branch",
            },
        ),
        ("--after", {"default": "", "metavar": "PROGRAM", "help": "only if --before is a program too"}),
        (
            "--setup",
            {"default": "", "metavar": "SCRIPT", "help": "what builds each worktree first, such as 'make build'"},
        ),
        ("--times", {"type": int, "default": 10, "metavar": "N", "help": "runs of each, 10 without it"}),
        (
            "--by",
            {
                "choices": list(measure.BY),
                "default": "time",
                "help": "what counts: " + ", ".join(f"{k} ({v})" for k, v in measure.BY.items()),
            },
        ),
        ("--limit", {"type": int, "default": 600, "metavar": "SECONDS", "help": "for one run"}),
        ("--alone", {"action": "store_true", "help": "wait until nothing else of `jig queue` runs"}),
        where="dir",
    )
    command(
        "check",
        "Says what a change lacks before its pull request. It runs the checks and fetches from origin.",
        lambda p, a: ship.check(p, a.dir, body=a.body and read_file(a.body)),
        FOLDER,
        ("--body", {"metavar": "FILE", "help": "also look at the text of the pull request"}),
        where="dir",
    )


def _pull_requests(command):
    """Opening a pull request, and correcting it."""
    command(
        "ship",
        "Opens the pull request of a task of nook that is complete. Without nook, see `jig open`. It approves the task, so nook pushes its branch "
        "and opens the pull request, writes the text of it, and lets it merge by itself if jig.toml says so.",
        lambda p, a: ship.ship(p, a.task, a.body, milestone=a.milestone, dry=a.dry),
        ("task", {"type": int}),
        ("body", {"help": "a file with the text"}),
        MILESTONE,
        dry=True,
    )
    command(
        "open",
        "Does the same for a worktree that is no task. It pushes the commit to BRANCH, opens the pull request, "
        "and lets it merge by itself if jig.toml says so.",
        lambda p, a: ship.open_pull(p, a.dir, a.branch, a.title, a.body, milestone=a.milestone, dry=a.dry),
        FOLDER,
        ("branch", {}),
        ("title", {}),
        ("body", {"help": "a file with the text"}),
        MILESTONE,
        dry=True,
        where="dir",
    )
    command(
        "push",
        "Pushes a correction to an open pull request, once CI has ended and something is wrong. Never with force.",
        lambda p, a: ship.push(p, a.dir, a.branch, a.why, a.dry),
        FOLDER,
        ("branch", {}),
        ("why", {"help": "what was wrong, in a few words"}),
        dry=True,
        where="dir",
    )


def _watching(command):
    """Looking at the work of others, and what follows a merge."""
    command(
        "watch",
        "Prints what moves, what stands still, what overlaps, and what failed, until it is stopped.",
        lambda p, a: watch.watch(p, a.once),
        ("--once", {"action": "store_true", "help": "print everything once"}),
    )
    command(
        "queue",
        "Runs a heavy command, such as a build, when it is its turn. The queue is one for all repositories of a "
        "person on this machine, and first come, first served. Output, exit code, and signals are those of the command.",
        lambda p, a: queue.show(_kinds(p)) if a.list else queue.queue(a.command, _kinds(p), a.kind, a.alone, a.limit),
        (
            "--kind",
            {
                "default": "build",
                "metavar": "NAME",
                "help": "build, measure, or one of jig.toml. Each has places of its own",
            },
        ),
        ("--alone", {"action": "store_true", "help": "run while nothing else of the queue runs"}),
        (
            "--limit",
            {
                "type": int,
                "default": queue.LIMIT,
                "metavar": "SECONDS",
                "help": f"stop it after this time, {queue.LIMIT} without it",
            },
        ),
        ("--list", {"action": "store_true", "help": "show who runs and who waits, since when"}),
    )
    command(
        "rerun",
        "Runs the failed jobs of a run of CI again, for a fault of the machine. Without WHY, it only shows their "
        "logs, which has to come first. It refuses while CI runs.",
        lambda p, a: rerun.rerun(p, a.run, a.why, a.dry),
        ("run", {"type": int, "help": "its number, which `jig watch` prints"}),
        ("why", {"nargs": "?", "default": "", "help": "why the change is not at fault, in a few words"}),
        dry=True,
    )
    command(
        "conflicts",
        "Shows which open work would conflict if it were merged now. It merges the tasks, the worktrees "
        "of `jig work`, and the open pull requests with each other and with the base branch, in a temporary "
        "folder. It fetches from origin and changes no branch and no file. In a worktree, it also sees what is not "
        f"committed. It does not see {conflicts.NOT_SEEN}.",
        lambda p, a: conflicts.conflicts(p, a.watch),
        ("--watch", {"action": "store_true", "help": "go on, and print every 5 minutes what is new or over"}),
    )
    count = {"type": int, "nargs": "?"}
    command(
        "hot",
        "Shows the files that most of the last COUNT merged pull requests changed.",
        lambda p, a: watch.hot(p, a.count),
        ("count", {**count, "default": 30}),
    )
    command(
        "rework",
        "Shows how many rounds of CI the last COUNT merged pull requests needed, and why, and which rules refused nothing meanwhile.",
        lambda p, a: watch.rework(p, a.count),
        ("count", {**count, "default": 10}),
    )
    command(
        "merged",
        "Ticks a closed issue in the tracking issue of the goal, which edits that issue on GitHub, "
        "pulls the base branch into the clone, and removes the worktree and the branch of `jig work` for it, if all of it was merged.",
        lambda p, a: lead.merged(p, a.what, a.dry),
        ("what", {"metavar": "ISSUE|BRANCH"}),
        dry=True,
    )


def _setting_up(command):
    """What a person runs once, and what Git calls."""
    command(
        "init",
        "Writes jig.toml with comments and a draft of .jig/goals.md into the clone, or with --person your own config.toml.",
        None,
        ("--person", {"action": "store_true"}),
        dry=True,
    )
    command(
        "allow",
        "Shows what the repository would run on this computer, and asks you, in a terminal, to agree.",
        lambda p, a: project.allow(p),
    )
    command(
        "install",
        "Writes two Git hooks into this clone, and with nook, the agent of jig into ~/.nook/nook.toml.",
        lambda p, a: install.install(p, not a.no_hooks, a.dry),
        ("--no-hooks", {"action": "store_true", "help": "only the agent"}),
        dry=True,
    )
    command(
        "uninstall",
        "Takes the agent and the hooks of jig out again.",
        lambda p, a: install.uninstall(p, a.dry),
        dry=True,
    )
    command("guide", "Prints all instructions for a lead.", lambda p, a: print(ways.guide(project.person())))
    command(
        "rules", "Prints the rules that need judgment, with yours.", lambda p, a: print(ways.judgment(project.person()))
    )
    command("test", "Runs the tests of jig itself.", None)
    command(
        "pre-push",
        "The Git hook: refuses a push that jig has not checked.",
        lambda p, a: install.pre_push(p),
        ("rest", {"nargs": "*"}),
    )
    command(
        "pre-commit",
        "The Git hook: refuses a commit in a worktree of the lead that nobody has claimed.",
        lambda p, a: install.pre_commit(p, a.at),
        ("rest", {"nargs": "*"}),
    )


def parser():
    """All commands with their arguments. `act` gets the project and the arguments."""
    p = argparse.ArgumentParser(prog="jig", description=ABOUT, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-C", dest="at", default=".", metavar="DIR", help="work as if started in DIR")
    sub = p.add_subparsers(dest="do", required=True, metavar="COMMAND")

    def command(name, about, act, *arguments, dry=False, where=None):
        c = sub.add_parser(name, help=about.split(". ")[0], description=about)
        c.set_defaults(act=act, where=where)
        for flags, options in arguments:
            c.add_argument(*flags.split(), **options)
        if dry:
            c.add_argument("--dry-run", dest="dry", action="store_true", help="only say what would happen")

    for group in (_for_agents, _beginning, _proof, _pull_requests, _watching, _setting_up):
        group(command)
    return p


NO_PROJECT = {"ways", "way", "guide", "rules"}
LENIENT = {"pre-push", "pre-commit", "uninstall", "stop", "queue"}
# These need neither GitHub nor a remote.
WITHOUT_GITHUB = NO_PROJECT | LENIENT | {"init", "allow", "install", "goal", "test", "measure"}
WITH_COMMAND = {"queue", "measure"}


def _kinds(p):
    return p.settings.queue if p else ()


def _project(a):
    """The project that a command is about. The queue works outside of one too."""
    if a.do in NO_PROJECT:
        return None
    try:
        found = project.find(a.dir if a.where and a.dir else a.at, lenient=a.do in LENIENT)
    except Refused:
        if a.do == "queue":
            return None
        raise
    if a.do not in WITHOUT_GITHUB and not found.git.exists(found.git.upstream):
        why = (
            f"{found.git.upstream} is not here. Fetch it, or correct `base` in jig.toml"
            if isinstance(found.repository, tuple)
            else ("the remote `origin` of this repository is not one on GitHub")
        )
        raise Refused(
            f"`jig {a.do}` needs the base branch on GitHub, and {why}. Without it, these work: "
            f"{', '.join(sorted(WITHOUT_GITHUB - {'pre-push', 'pre-commit'}))}"
        )
    return found


def _split(argv):
    """The arguments of jig, and what follows `--` for a command that starts another one, word for word."""
    at = 2 if argv[:1] == ["-C"] else int(bool(argv) and argv[0].startswith("-C"))
    if argv[at : at + 1] and argv[at] in WITH_COMMAND and "--" in argv:
        n = argv.index("--")
        return argv[:n], argv[n + 1 :]
    return argv, []


def act(a):
    """Does what the arguments say. Returns the exit code."""
    if os.environ.get("NOOK_TASK_ID") and a.do not in IN_A_TASK:
        raise Refused(
            "this is a task of nook: only step, ways, way, and queue are for you, and the rest is for the lead"
        )
    if a.do == "test":
        return tests()
    if a.do == "init":
        init.init(a.at, a.person, a.dry)
        return 0
    if a.where and a.dir:
        a.dir = Path(a.at, os.path.expanduser(a.dir)).resolve()
    code = a.act(_project(a), a)
    return code or 0 if a.do == "queue" else 0


def main(argv=None):
    # Git gives these to its hooks, and they would lead the questions about other worktrees astray.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR"):
        os.environ.pop(name, None)
    argv, command = _split(list(sys.argv[1:] if argv is None else argv))
    a = parser().parse_args(argv)
    a.command = command
    try:
        code = act(a)
    except Refused as e:
        sys.stdout.flush()
        print(e, file=sys.stderr)
        code = 1
    except (KeyboardInterrupt, BrokenPipeError):
        code = 130
    sys.exit(code)
