"""The agent for nook in `~/.nook/nook.toml`, and the Git hooks. Both can be taken out again."""

import json
import os
import re
import shlex
import shutil
import sys
import tomllib
from pathlib import Path

from . import effects, ship, take, ways
from .nook import Nook, not_passed
from .project import home
from .run import Refused

READING = ("step", "ways", "way *")


def nook_file():
    return home(".nook", "nook.toml")


# The agent.


def _marks(project):
    name = f"{project.agent_name} for {project.name}"
    return (
        f"# BEGIN jig {name}. Written by `jig install`, so do not change it here.\n",
        f"# END jig {name}\n",
    )


def _toml(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(k)} = {_toml(v)}" for k, v in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_toml(v) for v in value) + "]"
    return json.dumps(value, ensure_ascii=False)


def _source(project):
    """The agent that the project uses without jig. Ours is the same one with other instructions,
    so that it gets no more rights than the person gave the first one."""
    for file in (project.clone / "nook.toml", nook_file()):
        if file.is_file():
            for agent in tomllib.loads(file.read_text()).get("agent", []):
                if not agent["name"].startswith("jig") and agent["name"] != project.agent_name:
                    return agent
    raise Refused("NOT INSTALLED: nook has no agent for this project yet: nook init")


def make_agent(source, name, prompt, tools=(), command="", model="", timeout=""):
    """The settings of our agent, made from those of another one. Pure."""
    agent = {**source, "name": name, "prompt": prompt}
    if command:
        agent["command"] = command
    if timeout:
        agent["timeout"] = timeout
    if agent.get("kind") != "claude-code":
        if tools or model:
            raise Refused(
                "NOT INSTALLED: `tools` and `model` are only for agents of the kind claude-code. "
                "Set them in the `args` of the agent in nook.toml"
            )
        return agent
    args = list(agent.get("args", ()))
    if model:
        if "--model" in args:
            args[args.index("--model") + 1] = model
        else:
            args[:0] = ["--model", model]
    program = shlex.quote(str(ways.PROGRAM))
    allowed = [*tools, *(f"Bash({program} {c})" for c in READING)]
    if "--allowedTools" in args:
        at = args.index("--allowedTools") + 1
        args[at:at] = [t for t in allowed if t not in args]
    else:
        at = args.index("--") if "--" in args else len(args)
        args[at:at] = ["--allowedTools", *allowed]
    # A tool without brackets, such as `Skill`, has to be in the list of the tools that are there too.
    if "--tools" in args:
        at = args.index("--tools") + 1
        there = args[at].split(",")
        args[at] = ",".join(there + [t for t in tools if "(" not in t and t not in there])
    return {**agent, "args": args}


def block(project):
    """The text for `nook.toml` with our agent."""
    source = _source(project)
    parts = [ways.text("agent", "task.md").replace("JIG", shlex.quote(str(ways.PROGRAM)))]
    if project.instructions():
        parts.append(f"## This project\n\n{project.instructions()}")
    parts.append(f"## Principles\n\n{ways.text('agent', 'principles.md')}")
    text = "\n\n".join(parts)
    if "'''" in text or re.search(r"\{\w*\}", text):
        raise Refused(
            "NOT INSTALLED: the instructions have ''' or a word in braces, which nook.toml reads as something else"
        )
    before = source.get("prompt", "{task}").strip()
    if "'''" in before:
        raise Refused("NOT INSTALLED: the `prompt` of the agent in nook.toml has '''")
    who, s = project.person, project.settings
    command = os.path.expanduser(who.command)
    agent = make_agent(source, project.agent_name, "", s.tools, command, who.model, s.agent_timeout)
    begin, end = _marks(project)
    lines = [f"{k} = {_toml(v)}" for k, v in agent.items() if k != "prompt"]
    return f"\n{begin}[[agent]]\n" + "\n".join(lines) + f"\nprompt = '''\n{before}\n\n{text}\n'''\n{end}"


def without(text, project):
    """The text of a `nook.toml` without our block."""
    begin, end = _marks(project)
    if (text.count(begin), text.count(end)) not in ((0, 0), (1, 1)):
        raise Refused(f"NOT INSTALLED: the marks of jig in {nook_file()} are damaged: correct them by hand")
    if begin not in text:
        return text
    i, j = text.index(begin), text.index(end) + len(end)
    if i > j:
        raise Refused(f"NOT INSTALLED: the marks of jig in {nook_file()} are damaged: correct them by hand")
    return text[: i - 1 if text[:i].endswith("\n\n") or i == 1 else i] + text[j:]


def _nook_text():
    file = nook_file()
    return file.read_text() if file.exists() else ""


def up_to_date(project):
    return block(project) in _nook_text()


def _write(file, text):
    file.parent.mkdir(parents=True, exist_ok=True)
    real = Path(os.path.realpath(file))
    new = real.with_name(real.name + ".jig-new")
    new.write_text(text)
    if real.exists():
        shutil.copymode(real, new)
    os.replace(new, real)


# The hooks.

HOOKS = ("pre-commit", "pre-push")
MARK = "# Written by `jig install`."


def hook(name):
    program = shlex.quote(str(ways.PROGRAM))
    return (
        f"#!/bin/sh\n{MARK} `jig uninstall` takes it out.\n"
        f"[ -x {program} ] || {{ echo 'jig is gone from {ways.PROGRAM}: delete this hook, or bring it back' >&2; exit 1; }}\n"
        f"exec {program} {name}\n"
    )


def _ours(file):
    return "".join(file.read_text(errors="replace").splitlines()[1:2]).startswith(MARK)


def _hooks_folder(project):
    """Where Git looks for the hooks of this clone, if that is a place of this clone alone."""
    own = Path(project.git.out("rev-parse", "--path-format=absolute", "--git-common-dir"))
    folder = Path(project.git.out("rev-parse", "--path-format=absolute", "--git-path", "hooks"))
    lines = "\n".join(f"  {n}: exec {shlex.quote(str(ways.PROGRAM))} {n}" for n in HOOKS)
    if own.resolve() not in folder.resolve().parents:
        raise Refused(
            f"NOT INSTALLED: the setting core.hooksPath of Git leads to {folder}, which is not only for this clone. "
            f"Add these lines to the hooks there by hand, at their end:\n{lines}"
        )
    strange = [n for n in HOOKS if (folder / n).exists() and not _ours(folder / n)]
    if strange:
        raise Refused(
            f"NOT INSTALLED: {folder} has hooks that are not from jig: {', '.join(strange)}. "
            f"Add these lines to them by hand, at their end, and make the others:\n{lines}\n"
            "Then give --no-hooks to install only the agent"
        )
    return folder


def _install_agent(project, dry):
    """Writes our agent into `~/.nook/nook.toml`, and shows it."""
    old, new_block = _nook_text(), block(project)
    rest = without(old, project)
    new = rest + ("" if not rest or rest.endswith("\n") else "\n") + new_block
    try:
        before, after = tomllib.loads(rest), tomllib.loads(new)
    except tomllib.TOMLDecodeError as e:
        raise Refused(f"NOT INSTALLED: {nook_file()} would be no valid TOML: {e}") from e
    names = [a.get("name") for a in after["agent"]]
    if names.count(project.agent_name) != 1:
        raise Refused(
            f"NOT INSTALLED: {nook_file()} has an agent named {project.agent_name} that is not from here. "
            "Take it out, or give ours another name with `agent.name` in jig.toml"
        )
    if {**after, "agent": after["agent"][:-1]} != {**before, "agent": before.get("agent", [])}:
        raise Refused(f"NOT INSTALLED: it would change something else in {nook_file()}")
    would = "would write" if dry else "wrote"
    if new_block in old:
        print(f"the agent {project.agent_name} in {nook_file()} is up to date")
    else:
        if not dry:
            _write(nook_file(), new)
        print(f"{would} this at the end of {nook_file()}, and nothing else there:")
        print("\n".join("  " + (x if len(x) < 160 else x[:157] + "...") for x in new_block.strip().splitlines()))


def install(project, hooks=True, dry=False):
    """Writes the hooks into the clone, and with nook our agent into `~/.nook/nook.toml`."""
    project.trusted()
    effects.begin(project)
    folder, without_nook = _hooks_folder(project) if hooks else None, project.nook.absent
    if without_nook:
        print(
            f"only the Git hooks, and no agent for nook, because {without_nook}. Give the work to any agent: jig work"
        )
    else:
        _install_agent(project, dry)
    would = "would write" if dry else "wrote"
    for name in HOOKS:
        if not folder:
            break
        file = folder / name
        if file.exists() and file.read_text() == hook(name):
            print(f"the hook {file} is up to date")
            continue
        if not dry:
            folder.mkdir(exist_ok=True)
            file.write_text(hook(name))
            file.chmod(0o755)
        print(f"{would} the hook {file}")


def uninstall(project, dry=False):
    """Takes our agent and our hooks out again, and nothing else."""
    would = "would take" if dry else "took"
    old = _nook_text()
    new = without(old, project)
    if new != old:
        if not dry:
            _write(nook_file(), new)
        print(f"{would} the agent {project.agent_name} out of {nook_file()}")
    folder = Path(project.git.out("rev-parse", "--path-format=absolute", "--git-path", "hooks"))
    for name in HOOKS:
        file = folder / name
        if file.is_file() and _ours(file):
            if not dry:
                file.unlink()
            print(f"{would} out the hook {file}")
        elif file.is_file() and str(ways.PROGRAM) in file.read_text(errors="replace"):
            print(f"{file} is not from jig but starts it: take that line out by hand")
    print(f"what jig has on record stays in {project.state.folder}: delete it if you want")


BY_HAND = "JIG_BY_HAND"
# How long the hook waits for nook, which can be waiting for this very push.
ANSWER_SECONDS = 10


def _passed_in_nook(project, why):
    """Gives the question whether a commit passed in nook as a task that does not go by the rules of jig. No answer is a
    no. The reason of each no goes into `why`."""
    nook = Nook(project.clone, ANSWER_SECONDS)

    def reason(commit, branch):
        if branch == project.settings.base:
            return "no task is a push to the base branch"
        if nook.absent:
            return nook.absent + ("" if shutil.which("nook") else ", or not in the PATH that this push has")
        task = nook.task_of(branch)
        if not task:
            return "nook has no open task on this branch"
        result = nook.result(task["id"])
        if project.began(branch, result["agents"]):
            return f"jig began this task, or its agent worked on it, so it needs jig ship {task['id']}"
        return not_passed(result, commit)

    def ask(commit, branch):
        try:
            said = reason(commit, branch)
        except (Refused, ValueError) as e:
            said = f"nobody knows whether it passed: {e}"
        if said:
            why.append(f"{branch}: {said}")
        return not said

    return ask


def pre_push(project):
    """The hook: refuses a commit that `open`, `ship`, or `push` has not checked, and that no setting lets through."""
    if os.environ.get(BY_HAND):
        return
    # A file that nobody has agreed to does not decide what is let through.
    allowed, why = project.allowed(), []
    free = project.settings.free_branches if allowed else ()
    passed = _passed_in_nook(project, why) if allowed and project.settings.passed_in_nook else None

    def let_through(commit, branch):
        return project.state.get("pushes", commit) is not None or bool(passed and passed(commit, branch))

    bad = ship.refused_pushes(sys.stdin.read().splitlines(), let_through, free)
    if bad:
        more = ""
        if passed:
            more = f". `passed_in_nook` does not let it through: {'; '.join(why)}"
        elif shutil.which("nook") and not all(map(project.began, bad)):
            more = ". To let through what passes in nook: `passed_in_nook` in jig.toml, and then jig allow"
        raise Refused(
            f"NOT PUSHED: {' '.join(bad)}: jig has not checked this commit. For an agent: jig open, ship, or push. "
            f"For a person: {BY_HAND}=1 git push ...{more}"
        )


def pre_commit(project, folder):
    """The hook: refuses a commit in a worktree of the lead of which nobody said what it changes."""
    git = project.at(folder)
    top = Path(git.out("rev-parse", "--show-toplevel")).resolve()
    if os.environ.get(BY_HAND) or project.worktrees not in top.parents:
        return
    branch = git.branch()
    claim = project.state.get("claims", branch)
    # The work of an agent is committed by `take`, which looks at it first. Only a merge is made by hand there.
    if (
        claim
        and not claim.get("by_hand")
        and claim.get("onto") not in (None, "", project.git.upstream)
        and not os.environ.get(take.TAKING)
        and not git.exists("MERGE_HEAD")
    ):
        raise Refused(
            f"NOT COMMITTED: an agent leaves its work as it is, and the lead takes it in: jig take {branch} MESSAGE"
        )
    if not claim:
        raise Refused(
            f"NOT COMMITTED: nobody said what {branch or 'this'} changes: jig claim {branch} --touches PATH ..."
        )
