"""The way to a pull request: what is missing, opening it, and the few pushes after that."""

import re
import time
from pathlib import Path

from . import effects, evidence, github, kinds, measure, review, rules, steps
from .nook import passed_gates
from .nook import title as title_of
from .overlap import counts, unused
from .patterns import name_matches, outside
from .project import now
from .run import Refused, each, read_file, together

WAIT = 5
TRIES = 24
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):? +#(\d+)", re.I)


def _report(found, bad):
    """Sorts pairs of text and whether they refuse into what is wrong and what is only said."""
    for text, refuses in found:
        if refuses:
            bad.append(text)
        else:
            print(f"NOTE: {text}")


def step(project, folder):
    """Names the next thing to do in a worktree, or says that nothing is left. It changes no file there."""
    project.trusted()
    git = project.part(project.at(folder).out("rev-parse", "--show-toplevel"))
    claim = project.state.get("claims", git.branch(), {})
    # First, because everything after it would be about the wrong files.
    if claim.get("onto") and (out := outside(git.touched(), claim["touches"])):
        raise Refused(
            f"NEXT: it changes what this job does not name: {' '.join(out[:5])}. Take it back, and name the path in your last message"
        )
    if not claim.get("kind") and project.settings.test:
        print("NOTE: nobody said what kind of work this is, so jig judges only the checks and not the tests")
    if found := steps.left(project, git, claim):
        n, of, said = found
        raise Refused(f"NEXT, step {n} of {of}: {said}")
    if claim.get("onto") and not git.touched():
        raise Refused("NEXT: do the job. Nothing is changed yet")
    finish(project, git)
    print("DONE: end with your last message")


def finish(project, git):
    """The last step of an agent: what the rules and the checks can find. It also looks at what is not committed
    yet, and changes nothing."""
    bad = found_by_machine(project, git)
    for text in bad:
        print(f"NOT FINISHED: {text}")
    if bad:
        raise Refused(
            f"NEXT, the last step: correct these {len(bad)}" if len(bad) > 1 else "NEXT, the last step: correct this"
        )
    if project.settings.left_to_nook:
        print(
            project.nook.only("left to the gates of nook", "not run, because they need nook")
            + f": {', '.join(project.settings.left_to_nook)}"
        )
    print("nothing that a machine can find is left")


def found_by_machine(project, git):
    """What the rules and the checks say about a worktree as it is now, with what is not committed."""
    files, added, bad, kind = git.touched(), git.added(uncommitted=True), [], kinds.of(project, git.branch())
    found = rules.in_change(_rules(project, kind), files, added, git.gone(uncommitted=True))
    _forbidden(project, git, kind, found + rules.marks(added), bad)
    bad += evidence.run_checks(project, git, files, added, kind)
    lost = kinds.lost_tests(project, git, kind, uncommitted=True)
    if lost:
        print(
            f"NOTE: work of the kind {kind} keeps the old tests, and a person has to agree to these lines, which are gone:"
        )
        print(kinds.shown(lost))
    return bad


def _forbidden(project, git, kind, found, bad):
    """Reports what the rules found, and records which of them were of use."""
    for r in _rules(project, kind):
        if any(text.endswith(f": {r.reason}") for text, _ in found):
            effects.note(project, git, "forbid", r.reason)
    _report(found, bad)


def _rules(project, kind):
    return kinds.about(project.settings.forbid + project.person.forbid, kind)


def _task_of(project, git):
    """The open task of nook that works in this worktree, with its details, or None."""
    task = project.nook.task_of(git.branch()) if git.branch() else None
    return project.nook.task(task["id"]) if task else None


def _conflicts(project, git, branch):
    """The conflicts with the other open pull requests into the same branch."""
    setting = project.settings.conflicts
    pulls = [p for p in project.github.pulls() if p["headRefName"] != branch and p["baseRefName"] == git.base]
    me, gone = together(
        lambda: pulls and setting == "mine" and project.github.login(), lambda: git.bring(github.heads(pulls))
    )

    def look(p):
        """What to say about one pull request, or None."""
        try:
            if why := gone.get(p["headRefOid"]):
                raise Refused(why)
            files = git.conflicts(p["headRefOid"])
        except Refused as e:
            return f"nobody knows whether it conflicts with #{p['number']}: {str(e)[:160]}"
        return files and f"it conflicts with #{p['number']} in {' '.join(files[:4])}: wait, and merge that one in first"

    return [(text, counts(p, setting, me)) for p, text in each(look, pulls) if text]


NO_TEST = "jig note no-test DIR TEXT"


def lacks_test(project, git, kind, added):
    """Whether a correction adds nothing to a test, and nobody said why there can be no test."""
    if project.settings.test and not any(steps.counts(project, f) for f in git.committed_files()):
        return False  # Only what no test is about, such as a document.
    tested = any(lines for f, lines in added.items() if rules.matches(f, project.settings.tests))
    return kind == "bug-fix" and not tested and not evidence.verdict(project, git, evidence.NO_TEST, "patch")


def missing(project, folder, title="", body=None, branch=None):
    """Everything that a pull request of this worktree lacks. It fetches, and changes nothing else."""
    project.trusted()
    git, bad = project.at(folder), []
    git.fetch()
    branch = branch or git.branch()
    if not git.clean():
        bad.append("something is not committed")
    if not git.ancestor(git.upstream, "HEAD"):
        bad.append(f"{git.base} is not merged in")
    if len(git.out("merge-base", "--all", git.upstream, "HEAD").split()) != 1:
        bad.append(f"there is more than one point at which it left {git.base}")
    files, added = git.committed_files(), git.added()
    kind = kinds.of(project, git.branch()) or kinds.of(project, branch)
    if not files:
        bad.append("it changes nothing")
    _forbidden(project, git, kind, rules.in_commits(_rules(project, kind), git.messages()), bad)
    found = rules.in_change(_rules(project, kind), files, added, git.gone())
    _forbidden(project, git, kind, found + rules.marks(added), bad)
    if body is not None:
        _forbidden(project, git, kind, rules.in_pull_request(_rules(project, kind), title, body), bad)
    _report(_conflicts(project, git, branch), bad)
    lacks, has = evidence.missing(project, git, files, added, kind, review.how(project, git))
    bad += lacks
    without = kind == "bug-fix" and evidence.verdict(project, git, evidence.NO_TEST, "patch")
    if without:
        has.append(f"no test: {without}")
    elif lacks_test(project, git, kind, added):
        bad.append(
            f"a correction without a test that failed before it: add one, or say why there can be none: {NO_TEST}"
        )
    if slow := measure.lacks(project, git, kind):
        bad.append(slow)
    if idle := unused(project.state.get("claims", git.branch(), {}), git.branch(), files):
        # It does not refuse: what is held too long costs others time and this change nothing, and a correction can still need it.
        print(f"NOTE: {idle}")
    if git.clean():
        task = _task_of(project, git) if project.settings.checks_from_gates else None
        passed = passed_gates(task, git.head()) if task else ()
        bad += evidence.run_checks(project, git, files, added, kind, passed)
    for text in has:
        print(text)
    review.tell(project, git.branch())
    return bad


def check(project, folder, title="", body=None, branch=None):
    """Prints what is missing and refuses if anything is. Returns the commit that is ready: only that one
    may be pushed, because somebody can commit at any moment."""
    git = project.at(folder)
    tip = git.head()
    bad = missing(project, folder, title, body, branch)
    claim = project.state.get("claims", git.branch(), {})
    if not bad and not claim.get("by_hand") and (found := steps.left(project, git, claim)):
        bad.append(f"{found[2]}\nIf no test can show it: {NO_TEST}")
    for text in bad:
        print(f"NOT READY: {text}")
    if bad:
        raise Refused(f"{len(bad)} things are missing")
    if git.head() != tip:
        raise Refused(f"NOT READY: there is a new commit in {git.folder} since the look at it began")
    print("ready")
    return tip


# The hook `pre-push` lets a commit through only if one of the commands below has checked it, or if the
# settings say so.


def let_push(project, commit):
    project.state.put("pushes", commit, {"when": now()})


def refused_pushes(lines, let_through, free):
    """The branches in the lines that Git gives to `pre-push` whose commit nobody has checked. Pure, if
    `let_through` is, which gets the commit and the name that the branch has on the remote."""
    bad = []
    for line in lines:
        _, commit, to, _ = line.split()
        name = to.removeprefix("refs/heads/")
        if set(commit) == {"0"} or name == to or name_matches(name, free) or let_through(commit, name):
            continue
        bad.append(name)
    return bad


def _milestone(project, given, body):
    """The milestone of a pull request: the one that was given, or that of the issue that it closes."""
    issue = CLOSING.search(body)
    if not given and issue:
        given = (project.github.issue(issue[1])["milestone"] or {}).get("title")
    if not given and project.settings.require_milestone:
        raise Refused("NOT READY: it closes no issue with a milestone, so give --milestone")
    return given


def merges_itself(setting, milestone):
    """Whether the settings let a pull request with this milestone merge by itself."""
    return setting if isinstance(setting, bool) else milestone in setting


def _hold(project, number, branch):
    """Keeps a pull request from merging by itself while a finding waits for the person."""
    if not review.questions(project, branch):
        return False
    done = project.github.call("pr", "merge", str(number), "--disable-auto", ok=True)
    said = f": {done.stderr.strip()[:200]}" if done.returncode else ""
    print(f"#{number}: a person decides about a finding first, so it must not merge by itself{said}")
    return True


def _auto_merge(project, number, milestone, branch):
    if _hold(project, number, branch):
        return
    if not merges_itself(project.settings.auto_merge, milestone):
        print(f"#{number}: a person merges it")
        return
    way = f"--{project.settings.merge_method}"
    done = project.github.call("pr", "merge", str(number), "--auto", way, ok=True)
    if done.returncode:
        print(f"#{number}: it does not merge by itself, so ask a person to merge it: {done.stderr.strip()[:200]}")
    else:
        print(f"#{number}: it merges by itself once CI has passed")


def _open_pull(project, branch):
    return next((p for p in project.github.pulls() if p["headRefName"] == branch), None)


def _names_issue(issue, body, whose):
    if issue and not re.search(rf"#{issue}\b", body):
        raise Refused(
            f"NOT READY: the text does not name #{issue}, the issue of this {whose}: `Closes #{issue}`, or what is still open of it"
        )


def _text(project, git, body_file):
    """The text of a pull request with the numbers that belong to it, and the file that has it."""
    old = read_file(body_file)
    body = measure.with_numbers(project, git, old)
    if body == old:
        return old, body_file
    file = project.state.folder / "bodies" / f"{git.head()}.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(body)
    return body, file


def open_pull(project, folder, branch, title, body_file, milestone=None, dry=False):
    """Checks a worktree that is no task of nook, pushes it, and opens its pull request."""
    git = project.at(folder)
    body, body_file = _text(project, git, body_file)
    if branch == project.settings.base:
        raise Refused(f"NOT READY: {branch} is the base branch")
    claim = project.state.get("claims", git.branch())
    _names_issue((claim or {}).get("issue"), body, "work")
    milestone = _milestone(project, milestone, body)
    tip = check(project, folder, title, body, branch)
    if _open_pull(project, branch):
        raise Refused(f"NOT PUSHED: {branch} has an open pull request already: jig push DIR {branch} WHY")
    if dry:
        print(f"would push {branch} and open its pull request")
        return
    let_push(project, tip)
    git.call("push", "origin", f"{tip}:refs/heads/{branch}")
    more = ["--milestone", milestone] if milestone else []
    print(
        project.github.call(
            "pr", "create", "--base", git.base, "--head", branch, "--title", title, "--body-file", str(body_file), *more
        ).stdout.strip()
    )
    if claim:
        project.state.put("claims", git.branch(), {**claim, "opened": True})
    _auto_merge(project, project.github.pull(branch)["number"], milestone, git.branch())


def ship(project, number, body_file, milestone=None, dry=False):
    """Checks a task of nook, approves it if it needs review, and lets nook push it and open its pull
    request. The text of the pull request is the one that is given."""
    project.nook.need("NOT READY", "jig open DIR BRANCH TITLE FILE")
    read_file(body_file)
    task = project.nook.task(number)
    if task["state"] not in ("needs_review", "passed"):
        raise Refused(f"NOT READY: the task is {task['state']}")
    branch, checked, folder = task["branch"], task["commit"], task["worktree"]
    if not folder or not Path(folder).is_dir():
        raise Refused("NOT READY: the worktree of the task is not there")
    git = project.at(folder)
    if not checked or not git.ancestor(checked, "HEAD"):
        raise Refused("NOT READY: what the gates checked is not below this commit")
    body, body_file = _text(project, git, body_file)
    _names_issue((task["issue"] or {}).get("number"), body, "task")
    milestone = _milestone(project, milestone, body)
    pull = _open_pull(project, branch)
    tip = git.head()
    if pull and pull["headRefOid"] != tip:
        why = github.why_no_push(project.github.pull(pull["number"]), project.settings.ci_ignore)
        if why:
            raise Refused(f"NOT PUSHED: {why}")
    if check(project, folder, title_of(task), body, branch) != tip:
        raise Refused(f"NOT READY: there is a new commit in {git.folder} since the look at it began")
    # nook pushes only what its gates checked. A second push right after it would begin CI twice.
    if tip != checked:
        raise Refused(
            f"NOT READY: the gates have checked {checked[:8]} and not {tip[:8]}: "
            f"nook task recheck {number} --yes, and ship again when they have passed"
        )
    if dry:
        print(f"would {'approve' if task['state'] == 'needs_review' else 'push'} task {number}")
        return
    let_push(project, tip)
    if task["state"] == "needs_review":
        project.nook.call("task", "approve", str(number))
    elif not pull or pull["headRefOid"] != tip:
        project.nook.call("task", "pr", str(number))
    pull = _wait_for_pull(project, number, branch, tip)
    more = ["--milestone", milestone] if milestone else []
    project.github.call("pr", "edit", str(pull["number"]), "--body-file", str(body_file), *more)
    _auto_merge(project, pull["number"], milestone, branch)


def _wait_for_pull(project, number, branch, tip):
    """The pull request with this commit, once it is there. nook opens it a moment after a task has
    passed. If it does not, because a project turned that off, it is asked to."""
    for n in range(TRIES):
        pull = _open_pull(project, branch)
        if pull and pull["headRefOid"] == tip:
            return pull
        if n == TRIES // 2:
            project.nook.call("task", "pr", str(number), ok=True)
        time.sleep(WAIT)
    raise Refused(f"nook has opened no pull request yet. See why: nook status {number}. Then ship again")


def push(project, folder, branch, why, dry=False):
    """Pushes to an open pull request, only if something is wrong with it and all of it is known."""
    if len(why.split()) < 2:
        raise Refused("NOT PUSHED: say why in a few words. `jig rework` shows it later")
    pull = project.github.pull(branch)
    reason = github.why_no_push(pull, project.settings.ci_ignore)
    if reason:
        raise Refused(f"NOT PUSHED: {reason}")
    git = project.at(folder)
    git.fetch()
    if not git.exists(pull["headRefOid"]) or not git.ancestor(pull["headRefOid"], "HEAD"):
        raise Refused("NOT PUSHED: what is on GitHub is not below this commit")
    if pull["headRefOid"] == git.head():
        raise Refused("NOT PUSHED: this commit is on GitHub already")
    tip = check(project, folder, branch=branch)
    if dry:
        print(f"would push to #{pull['number']}")
        return
    _hold(project, pull["number"], git.branch())
    let_push(project, tip)
    git.call("push", "origin", f"{tip}:refs/heads/{branch}")
    reasons = project.state.get("reasons", pull["number"], [])
    project.state.put("reasons", pull["number"], [*reasons, {"when": now(), "why": why}])
    if measure.with_numbers(project, git, ""):
        old = project.github.json("pr", "view", str(pull["number"]), "--json", "body").get("body") or ""
        project.github.call("pr", "edit", str(pull["number"]), "--body", measure.with_numbers(project, git, old))
    print("pushed")
