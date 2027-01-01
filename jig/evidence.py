"""The records that a pull request needs, and the checks that run right away.

A record belongs to a commit, to a patch, or to what the change makes of some files. That of a patch stays when only the base branch was
merged in, because the change is still the same. That of a commit does not, because the base branch
can break the change from afar."""

import contextlib
import hashlib
import os
import shlex
import tempfile
from pathlib import Path

from . import choose, effects, kinds, rules
from .patterns import matches
from .project import now
from .run import Refused, each, shell, tail
from .settings import Evidence

NO_TEST = "no-test"


def _keys(git, belongs_to, only=()):
    commit = git.head()
    if belongs_to == "files":
        return [f"files-{git.files_id([f for f in git.committed_files() if matches(f, only)])}"]
    patch = git.patch_id() if belongs_to == "patch" else None
    return [commit] + ([f"patch-{patch}"] if patch else [])


def record(project, git, name, belongs_to, text, only=()):
    for key in _keys(git, belongs_to, only):
        project.state.put("records", f"{key}.{name}", {"when": now(), "commit": git.head(), "text": text})
    print(f"noted {name} for {git.head()[:8]}: {text}")


def forget(project, git, name, belongs_to):
    for key in _keys(git, belongs_to):
        project.state.remove("records", f"{key}.{name}")


def verdict(project, git, name, belongs_to, only=()):
    """What is on record for the change as it is now, or None."""
    for n, key in enumerate(_keys(git, belongs_to, only)):
        found = project.state.get("records", f"{key}.{name}")
        if found:
            older = f" (the same change at {found['commit'][:8]})" if n and found["commit"] != git.head() else ""
            return f"{found['when']} {found['text']}{older}"
    return None


def kind(project, name):
    if name == kinds.OLD_TESTS:
        return _old_tests(project)
    found = next((e for e in project.settings.evidence if e.name == name), None)
    if not found:
        known = ", ".join(e.name for e in project.settings.evidence) or "none"
        raise Refused(f"NOT NOTED: this project has no evidence named {name}. It has: {known}")
    return found


def _old_tests(project):
    return Evidence(kinds.OLD_TESTS, belongs_to="files", only=project.settings.tests, person=True)


def committed(git):
    if not git.clean():
        raise Refused("NOT NOTED: something is not committed, so nobody could say what the result is about")


def note(project, folder, name, text):
    """Records in words what no command can say."""
    git = project.at(folder)
    if name == "review" and not kind(project, name).command:
        raise Refused("NOT NOTED: a review has findings, and each needs an answer: jig review DIR FILE")
    belongs_to = "patch" if name == NO_TEST else kind(project, name).belongs_to
    if name == kinds.OLD_TESTS:
        raise Refused(f"NOT NOTED: only a person can agree to {name}, in a terminal: jig agree")
    if name != NO_TEST and kind(project, name).command:
        raise Refused(f"NOT NOTED: {name} has a command, and only its result counts: jig evidence {name} DIR")
    if len(text.split()) < 4:
        raise Refused("NOT NOTED: say what was looked at, what was found, and what is left")
    committed(git)
    record(project, git, name, belongs_to, text)


def collect(project, folder, name, args=(), dry=False):
    """Runs the command of a piece of evidence and records it if it ends with 0."""
    project.trusted()
    git, asked = project.at(folder), kind(project, name)
    if not asked.command and not asked.person:
        how = f"{asked.how}, then " if asked.how else ""
        raise Refused(f"NOT NOTED: {name} has no command: {how}jig note {name} DIR TEXT")
    if asked.person:
        raise Refused(f"NOT NOTED: only a person can agree to {name}, in a terminal: jig agree")
    committed(git)
    git.fetch()
    if not git.ancestor(git.upstream, "HEAD"):
        raise Refused(f"NOT NOTED: {git.base} is not merged in, so the result would be out of date at once")
    command = " ".join([asked.command, *(shlex.quote(a) for a in args)])
    if dry:
        print(f"would run in {git.folder}: {command}")
        return
    commit = git.head()
    log = project.state.folder / "logs" / f"{commit[:12]}.{name}.log"
    print(f"runs: {command}\nits output: {log}", flush=True)
    code = shell(command, git.folder, log, asked.seconds, tell(project, git))
    if code != 0:
        effects.note(project, git, "evidence", name)
        why = f"it did not end in {asked.seconds} seconds" if code is None else f"it ended with {code}"
        raise Refused(f"NOT NOTED: {name}: {why}:\n{tail(log)}")
    if git.head() != commit or not git.clean():
        raise Refused(f"NOT NOTED: the files or the commit in {git.folder} changed while {name} ran")
    last = tail(log).splitlines()
    record(project, git, name, asked.belongs_to, last[-1][:200] if last else "ended with 0", asked.only)


def open_work(project):
    """Git in each worktree with work of its own that is for the base branch."""
    for branch, folder in sorted(project.git.worktrees().items()):
        if branch != project.settings.base and folder.is_dir():
            git = project.part(folder)
            if git.upstream == project.git.upstream and git.committed_files():
                yield git


def about(git):
    """What a piece of work is, in one row: its branch and its first commit."""
    said = [line for _, text in git.messages()[-1:] for line in text.splitlines()]
    return choose.plain(": ".join([git.branch() or "no branch", *said[:1]]))[:150]


def one_of(found, nothing):
    """What a person decides about, if they named no worktree: `found` has pairs of a text and a value. They
    choose if it is more than one. It refuses with `nothing` if there is none."""
    if not found:
        raise Refused(nothing)
    if len(found) == 1:
        return found[0][1]
    at = choose.pick("What do you want to look at?", [*(text for text, _ in found), "Nothing now"], len(found))
    if at is None or at == len(found):
        raise Refused("nothing was changed")
    return found[at][1]


def _to_agree(project, name):
    """The evidence that waits for the person, as `one_of` wants it."""

    def look(git):
        needs = needed(project, git, git.committed_files(), git.added(), kinds.of(project, git.branch()))
        return [e.name for e, has in needs if e.person and not has and name in ("", e.name)]

    return [(f"{e} of {about(git)}", (git.folder, e)) for git, names in each(look, open_work(project)) for e in names]


def agree(project, folder=None, name=""):
    """Shows the person what a change makes of some files, and records that they agree. It needs a
    terminal, so that an agent does not agree by itself. It can come before the rest of the change.
    Without a folder, it is about what waits."""
    project.trusted()
    no_person = (
        "NOT AGREED: this is not a terminal, and only a person can agree. They open one, and run there: jig agree"
    )
    if folder is None:
        choose.person(no_person)
        folder, name = one_of(
            _to_agree(project, name), "NOT AGREED: nothing waits for you. For something else: jig agree NAME DIR"
        )
    git, asked = project.at(folder), kind(project, name)
    if not asked.person:
        raise Refused(f"NOT AGREED: nobody has to agree to {name}")
    # Other work can go on meanwhile, because the answer is only about these files.
    if left := sorted(f for f in git.uncommitted() if matches(f, asked.only)):
        raise Refused(
            f"NOT AGREED: commit these first, because you would agree to other files: {choose.plain(' '.join(left[:5]))}"
        )
    git.fetch()
    if not any(matches(f, asked.only) for f in git.committed_files()):
        raise Refused(f"NOT AGREED: nothing changes in {' '.join(asked.only)}")
    choose.person(no_person)
    seen = _keys(git, asked.belongs_to, asked.only)
    print(choose.visible(_shown(project, git, asked)))
    choices = ("Yes, I want this", "Not now: change nothing", "No, and say in your own words what should be different")
    at = choose.pick(f"{about(git)}. Do you want its {name} as shown above?", choices, 1)
    if at == 2 and (said := choose.line("What should be different, in any language: ")):
        raise Refused(f"NOT AGREED: nothing was recorded. Give this to the agent: {said}")
    if at != 0:
        raise Refused("NOT AGREED: nothing was recorded")
    if _keys(git, asked.belongs_to, asked.only) != seen:
        raise Refused("NOT AGREED: these files are other ones by now, so look again")
    record(project, git, name, asked.belongs_to, "a person agreed", asked.only)


def log_file(project, name):
    """Where the output of a command goes. A sandbox can forbid the folder of the records."""
    folder = project.state.folder / "logs"
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
    if not os.environ.get("NOOK_TASK_ID") and os.access(folder, os.W_OK):
        return folder / name
    return Path(tempfile.gettempdir()) / f"jig-{name}"


def tell(project, git):
    """What a command of the project gets to know, as variables."""
    return {
        "JIG_COMMIT": git.head(),
        "JIG_BASE": git.fork(),
        "JIG_BRANCH": git.branch(),
        "JIG_CLONE": str(project.clone),
        "JIG_STATE": str(project.state.folder),
        "JIG_CALLED_FROM": os.getcwd(),
    }


def _shown(project, git, asked):
    """What the person agrees to."""
    if asked.name == kinds.OLD_TESTS:
        found = kinds.lost_tests(project, git, kinds.of(project, git.branch()))
        if not found:
            raise Refused("NOT AGREED: no line of an old test is gone, or the kind of this work does not promise that")
        return f"These lines of old tests are gone:\n{kinds.shown(found)}"
    log = project.state.folder / "logs" / f"{git.head()[:12]}.{asked.name}.log"
    if shell(asked.command, git.folder, log, asked.seconds, tell(project, git)) != 0:
        raise Refused(f"NOT AGREED: what would show it failed:\n{choose.visible(tail(log))}")
    return log.read_text(errors="replace")


def needed(project, git, files, added, kind):
    """The evidence that this change needs, each with what is on record for it, or None."""
    asked = [e for e in kinds.about(project.settings.evidence, kind) if rules.needs(e, files, added)]
    if kinds.lost_tests(project, git, kind):
        asked.append(_old_tests(project))
    return [(e, verdict(project, git, e.name, e.belongs_to, e.only)) for e in asked]


def missing(project, git, files, added, kind, review):
    """The evidence that this change needs and does not have, and what it has. `review` says what to do
    without a review."""
    lacks, has = [], []
    for e, found in needed(project, git, files, added, kind):
        if found:
            has.append(f"{e.name}: {found}")
        else:
            how = f"jig evidence {e.name} DIR" if e.command else f"jig note {e.name} DIR TEXT"
            if e.person:
                how = "a person has to agree, in a terminal: jig agree"
            elif not e.command and e.name == "review":
                how = review
            elif not e.command:
                effects.note(project, git, "evidence", e.name)
            lacks.append(f"no {e.name}: {e.how + ', then ' if e.how else ''}{how}")
    return lacks, has


def run_checks(project, git, files, added, kind="", passed=()):
    """Runs the checks of the project and returns what fails. A check that passed on this very commit
    does not run again: `passed` names those of which nook knows that."""
    bad, clean = [], git.clean()
    for c in kinds.about(project.settings.checks, kind):
        if not rules.needs(c, files, added):
            continue
        name = f"{git.head()}.check-{c.name}-{hashlib.sha256(c.command.encode()).hexdigest()[:8]}"
        if clean and (c.name in passed or project.state.get("records", name)):
            continue
        log = log_file(project, f"{git.head()[:12]}.check-{c.name}.log")
        code = shell(c.command, git.folder, log, c.seconds, tell(project, git))
        if code != 0:
            effects.note(project, git, "check", c.name)
            why = f"did not end in {c.seconds} seconds" if code is None else "fails"
            bad.append(f"{c.name} {why}: {c.command}\n{tail(log)}")
        elif clean and not git.clean():
            effects.note(project, git, "check", c.name)
            bad.append(f"{c.name} changes files: {c.command}")
            clean = False
        elif clean and not os.environ.get("NOOK_TASK_ID"):
            project.state.put("records", name, {"when": now(), "commit": git.head(), "text": "passed"})
    return bad
