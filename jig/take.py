"""Taking in the work of an agent that the lead has started. Every step looks at what is there, so the
command can be stopped anywhere and called again."""

from . import kinds, rules, ship, steps
from .patterns import outside
from .run import Refused

WORD = "NOT TAKEN"
# Tells the hook for commits that it is `take` that commits.
TAKING = "JIG_TAKING"


def _look(git, touches):
    bad = outside(git.touched(), touches)
    if bad:
        raise Refused(
            f"{WORD}: it changes what nobody said it would: {' '.join(bad[:5])}. If that is right: "
            f"jig claim {git.branch()} --touches PATH... Otherwise take it back there"
        )


def _commit(project, git, message):
    if git.clean():
        return
    if len(message.split()) < 2:
        raise Refused(f"{WORD}: it is not committed yet, so say what it does: jig take {git.branch()} MESSAGE")
    entries = kinds.about(project.settings.forbid + project.person.forbid, kinds.of(project, git.branch()))
    bad = [text for text, refuses in rules.in_commits(entries, [("here", message)]) if refuses]
    if bad:
        raise Refused(f"{WORD}: {bad[0]}")
    git.call("add", "-A")
    git.call("commit", "-q", "-m", message, env={TAKING: "1"})
    print(f"committed {git.head()[:8]}")


def take(project, branch, message="", dry=False, no_test=""):
    """Checks the work of an agent, commits it, merges it into the branch that it was made for, and removes
    its worktree and its branch, but only once all of it has arrived."""
    project.trusted()
    if no_test and len(no_test.split()) < 4:
        raise Refused(f"{WORD}: say why no test can show it, in at least four words")
    claim = project.state.get("claims", branch)
    onto = (claim or {}).get("onto")
    if not onto or onto == project.git.upstream:
        raise Refused(
            f"{WORD}: {branch} comes back to no other branch. One that does began with: jig work {branch} --onto BASE"
        )
    trees = project.git.worktrees()
    if onto not in trees:
        raise Refused(f"{WORD}: {onto} is checked out nowhere, so nothing can be merged into it")
    target = project.at(trees[onto])
    there = project.git.exists(f"refs/heads/{branch}")
    if branch in trees:
        git = project.part(trees[branch])
        if not claim.get("taken") or not git.clean() or claim["taken"] != git.head():
            _merge_ready(project, git, target, claim, message, dry, no_test)
            if dry:
                return
            claim["taken"] = git.head()
            project.state.put("claims", branch, claim)
    elif not claim.get("taken") or there and target.out("rev-parse", branch) != claim["taken"]:
        raise Refused(
            f"{WORD}: {branch} has no worktree, and it did not arrive in {onto} yet. Get it back: git worktree add DIR {branch}"
        )
    if dry:
        print("it is taken in already, and only the worktree and the branch would go")
        return
    if not target.ancestor(claim["taken"], "HEAD"):
        if not target.clean():
            raise Refused(f"{WORD}: something in {target.folder} is not committed")
        # Never leave the worktree of the lead in the middle of a merge.
        if target.call("merge", "-q", "--no-edit", claim["taken"], ok=True).returncode:
            target.call("merge", "--abort", ok=True)
            raise Refused(f"{WORD}: it could not be merged into {onto}, and nothing was changed there")
        print(f"merged into {onto}")
    if branch in trees:
        project.git.call("worktree", "remove", trees[branch])
    if there:
        target.call("branch", "-q", "-d", branch)
    project.state.remove("claims", branch)
    project.state.remove("reviews", branch)
    project.state.remove("measures", branch)
    print(f"{branch} is in {onto}, and its worktree and its branch are gone")


def _merge_ready(project, git, target, claim, message, dry, no_test):
    """Refuses unless the work is complete and fits, and commits it."""
    if not git.touched():
        raise Refused(f"{WORD}: it changes nothing yet")
    _look(git, claim["touches"])
    if not target.clean():
        raise Refused(f"{WORD}: something in {target.folder} is not committed")
    bad = ship.found_by_machine(project, git)
    # What the agent says counts for nothing: without a record of these very files, the tests run now.
    if not bad and (found := steps.left(project, git, claim, no_test)):
        bad.append(
            f"{found[2]}\nIts agent goes on with: jig step {git.folder}\n"
            f"If no test can show it: jig take {git.branch()} MESSAGE --no-test WHY"
        )
    if bad:
        raise Refused("\n".join(f"{WORD}: {text}" for text in bad))
    # A check can have made files of its own.
    _look(git, claim["touches"])
    if dry:
        print("it could be taken in")
        return
    _commit(project, git, f"{message}\n\nNo test shows this: {no_test}" if no_test and message else message)
    files = target.conflicts(git.head())
    if files:
        raise Refused(
            f"{WORD}: it conflicts with {claim['onto']} in {' '.join(files[:5])}. Merge {claim['onto']} into it in {git.folder}, "
            "correct that, and call this again"
        )
