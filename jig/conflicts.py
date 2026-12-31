"""What would conflict if it were merged now: open work with each other and with the base branch."""

import tempfile
import time
from itertools import combinations

from . import github, overlap
from .run import Refused, each

EVERY = 300
NOT_SEEN = "what Git ignores, other clones, and changes that fit together as text and not in what they do"


def _commit(project, git, work, store, gone):
    """The commit that stands for a piece of work. `gone` says of which commits GitHub has none."""
    if work.folder:
        return project.at(work.folder).as_it_is(store)
    if not work.pull:
        raise Refused("it has no files yet")
    if work.pull["baseRefName"] != git.base:
        raise Refused(f"it goes into {work.pull['baseRefName']}")
    if why := gone.get(work.pull["headRefOid"]):
        raise Refused(why)
    return work.pull["headRefOid"]


def look(project):
    """Merges each two pieces of work, only in a temporary folder.

    Returns the conflicts as pairs of names with their files, what nobody knows with the reason, and the
    names of what was looked at."""
    git = project.git
    works = overlap.in_work(project, fetch=True)
    gone = git.bring(
        github.heads(w.pull for w in works.values() if w.pull and not w.folder and w.pull["baseRefName"] == git.base)
    )
    found, unknown = {}, {}
    with tempfile.TemporaryDirectory(prefix="jig-") as store:
        env, sides = git.apart(store), {git.base: git.upstream}
        for name, work in works.items():
            try:
                sides[name] = _commit(project, git, work, store, gone)
            except Refused as e:
                unknown[name] = str(e)

        def merge(pair):
            a, b = pair
            try:
                return git.conflicts(sides[b], sides[a], env), None
            except Refused as e:
                return [], str(e)

        for (a, b), (files, why) in each(merge, combinations(sides, 2)):
            if why:
                unknown[f"{a} and {b}"] = why
            elif files:
                found[a, b] = files
    return found, unknown, [n for n in sides if n != git.base]


def lines(found, unknown):
    """The conflicts for a person. What could not be looked at is said, and never counts as none. Pure."""
    said = []
    for (a, b), files in found.items():
        more = f" and {len(files) - 5} more" if len(files) > 5 else ""
        said.append(f"CONFLICT: {a} and {b} in {' '.join(files[:5])}{more}")
    return said + [f"NOT LOOKED AT: {name}: {' '.join(why.split())[:200]}" for name, why in unknown.items()]


def conflicts(project, watch=False):
    """Prints the conflicts once, or every few minutes what is new and what is over."""
    old, before = None, {}
    while True:
        try:
            found, unknown, names = look(project)
            new = lines(found, unknown)
            if old is None:
                print("\n".join(new) or "no conflict", flush=True)
                print(f"looked at: {', '.join(names) or 'nothing, because nothing is open'}", flush=True)
                print(f"not seen: {NOT_SEEN}", flush=True)
            else:
                # A conflict with work that nobody could look at now is not over.
                over = [p for p in before if p not in found and not {*p, " and ".join(p)} & set(unknown)]
                for line in [x for x in new if x not in old] + [f"over: {a} and {b}" for a, b in over]:
                    print(line, flush=True)
            old, before = new, {**{p: f for p, f in before.items() if {*p, " and ".join(p)} & set(unknown)}, **found}
        except Exception as e:  # noqa: BLE001  A watcher that ends without a word is worse than a wrong line.
            if not watch:
                raise
            print(f"conflicts failed: {str(e)[:200]}", flush=True)
        if not watch:
            return
        time.sleep(EVERY)
