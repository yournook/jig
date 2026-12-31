"""Which work changes which files, so that no two pieces of work wait for each other at the end."""

import shlex
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .nook import CLOSED
from .patterns import matches, shared
from .run import Refused, together
from .settings import Settings


@dataclass
class Work:
    """A piece of open work. `refuses` is false for what the settings only mention. `folder` is its
    worktree, and `pull` its pull request, if there are any. `onto` is the branch that it comes back to by
    its claim, and `over` the one that it was made from as Git shows it, if nobody has claimed for it."""

    who: str
    files: set = field(default_factory=set)
    onto: str = ""
    refuses: bool = True
    folder: Path | None = None
    pull: dict | None = None
    branch: str = ""
    over: str = ""
    alone: bool = False


def in_work(project, more="", fetch=False):
    """Every open task, worktree of the lead, and pull request, by its name: `task N`, the branch, or
    `#N`. Its files are those that it has changed and those that it has claimed. What it only has from the
    branch that it comes back to is not its own. `more` names further fields of a pull request, and with
    `fetch`, what is new on GitHub is fetched first."""
    fields = "number,headRefName,headRefOid,baseRefName,files,author" + (more and f",{more}")
    mine = project.settings.conflicts == "mine"
    trees, tasks, pulls, me, _ = together(
        project.git.worktrees,
        project.nook.tasks,
        lambda: project.github.pulls(fields=fields),
        lambda: mine and project.github.login(),
        lambda: fetch and project.git.fetch(),
    )
    found, seen, closed = {}, {}, set()
    claimed = {b: project.state.get("claims", b, {}) for b in project.state.names("claims")}

    def files_of(branch):
        claim = claimed.get(branch, {})
        files = set(claim.get("touches", ()))
        folder, over = trees.get(branch), ""
        folder = folder if folder and folder.is_dir() else None
        if folder:
            over = "" if claim else made_from(project, branch, trees, claimed)
            files |= project.part(folder, over).touched()
        return {
            "files": files,
            "onto": claim.get("onto", ""),
            "folder": folder,
            "branch": branch,
            "over": over,
            "alone": claim.get("alone", False),
        }

    for t in tasks:
        if t["state"] in CLOSED:
            closed.add(t["branch"])
        else:
            seen[t["branch"]] = Work(f"task {t['id']} ({t['state']})", **files_of(t["branch"]))
            found[f"task {t['id']}"] = seen[t["branch"]]
    for branch, folder in trees.items():
        # A worktree elsewhere can belong to anything, so it counts only if somebody has claimed for it.
        if (
            branch in seen
            or branch in closed
            or branch not in claimed
            and project.worktrees not in folder.resolve().parents
        ):
            continue
        its = files_of(branch)
        if its["files"]:
            found[branch] = seen[branch] = Work(f"the worktree {branch}", **its)
    for p in pulls:
        if p["headRefName"] in seen:
            seen[p["headRefName"]].pull = p
        else:
            files = {f["path"] for f in p["files"]}
            found[f"#{p['number']}"] = Work(
                f"#{p['number']}",
                files,
                refuses=counts(p, project.settings.conflicts, me),
                pull=p,
                branch=p["headRefName"],
                alone=claimed.get(p["headRefName"], {}).get("alone", False),
            )
    return found


def made_from(project, branch, trees, claims):
    """The open branch that a worktree was made from, or an empty text: the nearest one of which it has all
    commits, or some if that one is claimed as a base. Between two unclaimed branches that both went on, Git
    cannot say which came first. Then everything counts, because too much is refused and too little is lost."""
    git, here = project.git, f"refs/heads/{branch}"
    if git.ancestor(here, git.upstream):
        return ""
    bases, found = {c.get("onto") for c in claims.values()}, []
    for other in trees:
        at = git.call("merge-base", f"refs/heads/{other}", here, ok=True).stdout.strip()
        if other in (branch, project.settings.base) or not at or git.ancestor(at, git.upstream):
            continue
        base = other in bases or other in claims and claims[other].get("onto") in (None, "", git.upstream)
        whole = at == git.out("rev-parse", f"refs/heads/{other}") != git.out("rev-parse", here)
        if base or whole:
            found.append((int(git.out("rev-list", "--count", f"{at}..{here}")), not base, other))
    return min(found)[2] if found else ""


def kin(works, branch, onto=""):
    """The names of the work that a branch comes back to, also in several steps, and of what comes back to it. Pure."""
    parent = {w.branch or name: w.onto or w.over for name, w in works.items()} | {branch: onto}

    def way(b):
        found = []
        while b and b not in found:
            found.append(b)
            b = parent.get(b)
        return found

    return {name for name, w in works.items() if (w.branch or name) in way(branch) or branch in way(w.branch or name)}


def counts(pull, setting, me):
    """Whether a pull request of somebody can hold this work up, or is only mentioned."""
    return setting == "all" or setting == "mine" and pull["author"]["login"] == me


def against(touches, works, allowed=()):
    """The other work that changes the same files or has to be alone, as pairs of text and whether that refuses."""
    found = []
    for name, w in works.items():
        both = [] if name in allowed else shared(touches, w.files)
        if w.alone and name not in allowed:
            found.append((f"{w.who} works alone until it has ended", w.refuses))
        elif both:
            found.append((f"{w.who} changes {' '.join(both[:5])} too", w.refuses))
    return found


def refuse(word, touches, works, allowed=(), alone=False):
    """Refuses work that would change what other open work changes, or that has to be alone and is not."""
    others = [w.who for name, w in works.items() if name not in allowed and w.refuses]
    if alone and others:
        raise Refused(
            f"{word}: with --alone, nothing else may be under way, and first these have to end: {', '.join(others)}"
        )
    for text, refuses in against(touches, works, allowed):
        if refuses:
            why = "" if "works alone" in text else ", so one of the two would wait for the other"
            raise Refused(f"{word}: {text}{why}. Give this work to it, or wait until it is done")
        print(f"NOTE: {text}")


def pairs(works):
    """Two pieces of work each that change the same file, with the files. A branch that comes back to
    another one does not count with it."""
    names = sorted(works)
    return {
        (a, b): both
        for n, a in enumerate(names)
        for b in names[n + 1 :]
        if b not in kin(works, works[a].branch or a, works[a].onto or works[a].over)
        and (both := shared(works[a].files, works[b].files))
    }


def unused(claim, branch, files):
    """What to say about paths that are claimed and that the change does not touch, or None. Pure."""
    claimed = claim.get("touches", ())
    idle = [t for t in claimed if not shared([t], files)]
    rest = [t for t in claimed if t not in idle]
    if not idle or not rest:
        return None
    alone = " --alone" if claim.get("alone") else ""
    return f"claimed, and not changed: {' '.join(idle)}. Other work waits for that. This gives it back: jig claim {branch}{alone} --touches {shlex.join(rest)}"


def check_paths(touches, tracked, too_wide=(), most=Settings.max_files, alone=False):
    """What is wrong with the paths that a piece of work names, or None. A folder without folders in it can have
    any size, because only its single files are smaller. Pure."""
    for p in touches:
        parts = p.strip("/").split("/")
        if p.startswith("/") or not p.strip("/") or "." in parts or ".." in parts:
            return f"`{p}` is no path below the root of the repository"
        if not alone and p.strip("/") in {w.strip("/") for w in too_wide}:
            return f"`{p}` is too wide: name the files and folders in it"
        if any(x in p for x in "*?"):
            return f"`{p}` is a pattern: name files and folders"
        inside = [f for f in tracked if matches(f, [p])]
        depth = len(p.strip("/").split("/"))
        folders = Counter("/".join(f.split("/")[: depth + 1]) for f in inside if f.count("/") > depth)
        if len(inside) > most and folders and not alone:
            named = ", ".join(f"{f} ({n})" for f, n in folders.most_common(8)) + (", ..." if len(folders) > 8 else "")
            return (
                f"`{p}` is too wide: it has {len(inside)} files, and work beside other work may claim a folder with at most {most}. "
                f"Name what it changes in there. The folders are {named}. If it needs all of it: --alone"
            )
        above = "/".join(parts[:-1])
        if not inside and above and not any(f.startswith(above + "/") for f in tracked):
            return f"`{p}` is not in the repository, and neither is the folder {above}"
    return None
