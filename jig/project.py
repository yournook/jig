"""The project at hand: its clone, its repository, its settings, and what jig has on record."""

import fcntl
import hashlib
import json
import os
import re
import shutil
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from urllib.parse import quote, unquote

from . import choose
from . import settings as conf
from .git import Git
from .github import GitHub, parse_remote
from .nook import Nook
from .run import Refused, run


def home(*parts):
    return Path(os.path.expanduser("~"), *parts)


def person_file():
    return home(".config", "jig", "config.toml")


def person():
    """The settings of the person, or the defaults if there is no file."""
    file = person_file()
    return conf.parse_person(file.read_text(), str(file)) if file.exists() else conf.Person()


class State:
    """What jig keeps for one repository: JSON files in a folder of its own."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def _file(self, kind, name):
        return self.folder / kind / (quote(str(name), safe="") + ".json")

    def get(self, kind, name, default=None):
        file = self._file(kind, name)
        try:
            return json.loads(file.read_text())
        except FileNotFoundError:
            return default
        except ValueError as e:
            raise Refused(f"{file} is damaged. Look at it, and delete it if it is of no use") from e

    def put(self, kind, name, value):
        file = self._file(kind, name)
        file.parent.mkdir(parents=True, exist_ok=True)
        new = file.with_suffix(f".{os.getpid()}.new")
        new.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")
        os.replace(new, file)

    def remove(self, kind, name):
        self._file(kind, name).unlink(missing_ok=True)

    def names(self, kind):
        return sorted(unquote(f.stem) for f in (self.folder / kind).glob("*.json"))

    @contextmanager
    def lock(self):
        """Keeps a second jig from looking for overlaps between the look and the claim of this one."""
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(self.folder / "lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield


class Project:
    """Everything that a command needs to know about where it is."""

    def __init__(self, clone, repository, state, found, who, problem=None):
        self.clone, self.settings, self.person, self.state = clone, found, who, state
        self.repository, self.problem = repository, problem
        self.git = Git(clone, found.base)
        self.nook = Nook(clone)

    @property
    def github(self):
        if not isinstance(self.repository, tuple):
            raise Refused("the remote `origin` of this repository is not one on GitHub")
        return GitHub(*self.repository)

    @property
    def name(self):
        return "/".join(self.repository[1:]) if isinstance(self.repository, tuple) else self.repository

    @property
    def worktrees(self):
        """Where jig makes the worktrees of the agents that the lead starts itself."""
        given = self.settings.worktrees
        folder = (
            self.clone / Path(given).expanduser() if given else self.clone.with_name(self.clone.name + ".worktrees")
        )
        return Path(os.path.realpath(folder))

    @property
    def agent_name(self):
        return self.settings.agent_name or f"jig-{self.clone.name}"

    def at(self, folder):
        """Git in one worktree of this project."""
        return Git(folder, self.settings.base)

    def part(self, folder, onto=""):
        """Git in one worktree, where work that comes back to another branch is measured from there."""
        git = self.at(folder)
        onto = onto or self.state.get("claims", git.branch(), {}).get("onto")
        if onto and git.exists(f"refs/heads/{onto}"):
            git.upstream = f"refs/heads/{onto}"
        return git

    def began(self, branch, agents=()):
        """Whether the work on a branch goes by the rules of jig: jig began it, or the agent of jig is among the
        `agents` that worked on its task in nook. Each sign can be missing: a `start` that was stopped has recorded
        nothing, and `start` can give another agent. Of other work, jig only knows by `jig claim`."""
        claim = self.state.get("claims", branch)
        return self.agent_name in agents or bool(claim) and not claim.get("by_hand")

    def goals(self):
        """What counts in this project, in order, or an empty text."""
        file = self.clone / conf.GOALS
        return conf.parse_goals(file.read_text(), str(file)) if file.is_file() else ""

    def instructions(self):
        """What the project tells all of its agents: what counts, and its extra instructions."""
        goals = self.goals()
        what_counts = f"### What counts\n\n{goals}" if goals else ""
        return "\n\n".join(x for x in (what_counts, self._extra()) if x)

    def _extra(self):
        if not self.settings.instructions:
            return ""
        file = self.clone / self.settings.instructions
        if not file.is_file():
            raise Refused(f"jig.toml: `agent.instructions` names {file}, which is not there")
        return file.read_text().strip()

    # A cloned repository can bring commands, so the person agrees to them once for each content.

    def _brought(self):
        """The files of the repository that say what jig runs and what agents are told."""
        files = [self.clone / "jig.toml", self.clone / "nook.toml"]
        files += sorted(f for f in (self.clone / ".jig").rglob("*") if f.is_file() and "__pycache__" not in f.parts)
        if self.settings.instructions:
            files.append(self.clone / self.settings.instructions)
        return [f for f in dict.fromkeys(files) if f.is_file()]

    def digest(self):
        sums = [(os.path.relpath(f, self.clone), hashlib.sha256(f.read_bytes()).hexdigest()) for f in self._brought()]
        return hashlib.sha256(json.dumps(sums).encode()).hexdigest() if sums else None

    def allowed(self):
        digest = self.digest()
        return digest is None or self.state.get("allowed", digest) is not None

    def trusted(self):
        """Refuses unless the person has agreed to what the repository brings."""
        if self.problem:
            raise self.problem
        if not self.allowed():
            brought = " or ".join(dict.fromkeys(os.path.relpath(f, self.clone).split("/")[0] for f in self._brought()))
            raise Refused(
                f"NOT ALLOWED: {brought} in {self.clone} is new or has changed, and it "
                "says which commands run here. A person has to read it and run `jig allow` in a terminal"
            )
        return self


def _host(name):
    """The real name of a host, which can be a short name in the settings of SSH."""
    if "." in name:
        return name
    found = re.search(r"^hostname (\S+)", run(["ssh", "-G", "--", name], ok=True).stdout, re.M)
    return found[1] if found else name


def find(folder, lenient=False):
    """The project of a folder. The settings always come from the clone itself and never from the
    branch of a task, so that no change can loosen the rules that it is judged by. With `lenient`,
    settings that cannot be read are replaced by the defaults, which a Git hook needs."""
    folder = Path(folder).expanduser()
    here = run(["git", "-C", folder, "worktree", "list", "--porcelain"], ok=True)
    if here.returncode:
        raise Refused(f"{folder} is not in a Git repository")
    first = here.stdout.split("\n\n")[0].splitlines()
    if "bare" in first:
        raise Refused("this repository is bare, and jig needs a clone with a working tree")
    clone = Path(os.path.realpath(first[0].partition(" ")[2]))
    # The first is the address after the rules of Git for other addresses, and the second is what is written.
    asked = (["remote", "get-url", "origin"], ["config", "--get", "remote.origin.url"])
    urls = (run(["git", "-C", clone, *q], ok=True).stdout.strip() for q in asked)
    remote = next((r for u in urls if u and (r := parse_remote(u))), None)
    if remote:
        repository = (_host(remote[0]).lower(), *remote[1:])
        place = Path(*(p.lower() for p in repository))
    else:
        repository = clone.name
        place = Path("local", f"{clone.name}-{hashlib.sha256(str(clone).encode()).hexdigest()[:8]}")
    problem = None
    try:
        text, nook = ((clone / f).read_text() if (clone / f).is_file() else "" for f in ("jig.toml", "nook.toml"))
        found, who = conf.parse_project(text, nook, str(clone / "jig.toml")), person()
    except (Refused, UnicodeDecodeError) as e:
        if not lenient:
            raise
        found, who, problem = conf.Settings(), conf.Person(), Refused(str(e))
    if not found.base:
        found = _with_base(found, clone)
    return Project(clone, repository, State(home(".local", "state", "jig") / place), found, who, problem)


def _with_base(found, clone):
    git = Git(clone)
    head = git.call("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", ok=True).stdout.strip()
    base = head.removeprefix("origin/") or next(
        (b for b in ("main", "master", git.branch()) if b and git.exists(f"origin/{b}")), git.branch() or "main"
    )
    return replace(found, base=base)


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def free_gb(folder):
    return shutil.disk_usage(folder).free >> 30


def allow(project):
    """Shows what the repository brings, and records that the person agrees. It needs a terminal, so
    that an agent does not agree by itself."""
    if project.problem:
        raise project.problem
    if project.allowed():
        print("nothing here needs your permission, or you have given it already")
        return
    # Only what is shown here is allowed, and not what somebody writes while the person reads.
    found, digest = project.settings, project.digest()

    def shown(text):
        # A new line in a command gets a mark, so that what follows does not look like an entry of this list.
        return choose.visible(str(text)).replace("\n", "\n    | ")

    print(f"{shown(project.clone)} brings these files:")
    for f in project._brought():
        print(f"  {shown(os.path.relpath(f, project.clone))}")
    print("\njig would run these commands, with all of your rights:")
    for c in found.checks:
        print(f"  check {shown(c.name)}: {shown(c.command)}")
    for e in found.evidence:
        if e.command:
            print(f"  evidence {shown(e.name)}: {shown(e.command)}")
    if found.test:
        print(f"  test: {shown(found.test.command)}")
        if found.test.share:
            print(f"    with links to {shown(', '.join(found.test.share))}")
    if found.tools:
        print(f"\nIts agents may use without asking: {shown(', '.join(found.tools))}")
    if found.instructions:
        print(f"Its agents are told what is in {shown(found.instructions)}")
    if (project.clone / conf.GOALS).is_file():
        print(f"Its agents are told what is in {conf.GOALS}")
    if found.auto_merge:
        print("Pull requests would merge by themselves once CI has passed")
    if found.passed_in_nook:
        print(
            "Tasks that passed in nook could be pushed without the review and evidence of jig, but for those of jig itself"
        )
    print("\nRead the files first. The scripts that these commands start count as well.")
    choose.person("NOT ALLOWED: only a person can agree, in a terminal: jig allow")
    choices = ("No, allow nothing", "Yes, allow all of it, until one of these files changes")
    if choose.pick("Do you allow all of this?", choices, 0) != 1:
        raise Refused("NOT ALLOWED: nothing was changed")
    project.state.put("allowed", digest, {"when": now()})
    print("allowed")
