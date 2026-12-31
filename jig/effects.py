"""When each rule of the settings refused something last, to find those that never do."""

import hashlib
import time
from datetime import datetime
from pathlib import Path

from .project import State


def _key(kind, name):
    return hashlib.sha256(f"{kind} {name}".encode()).hexdigest()[:16]


def _places(project):
    """Our own records, and a folder in the Git folder of the clone. The sandbox of an agent can keep it
    from writing the first, and most rules refuse something in a task."""
    common = project.git.out("rev-parse", "--path-format=absolute", "--git-common-dir")
    return project.state, State(Path(common, "jig"))


def note(project, git, kind, name):
    """Records that a rule has refused something now, or has said something if it only says it."""
    for place in _places(project):
        try:
            place.put("effects", _key(kind, name), {"rule": f"{kind} {name}", "at": time.time()})
            return
        except OSError:
            continue
    print(f"NOTE: it could not be recorded that {kind} {name} was of use, so `jig rework` can call it quiet")


def rules(project):
    """The rules of the project and of the person. Gates of nook are not among them: jig does not see
    what they refuse."""
    s = project.settings
    found = [("forbid", r.reason) for r in (*s.forbid, *project.person.forbid)]
    found += [("check", c.name) for c in s.checks if not s.checks_from_gates]
    return list(dict.fromkeys(found + [("evidence", e.name) for e in s.evidence]))


def begin(project):
    """Records since when each rule is there. A new one has had no chance to refuse anything yet."""
    for rule in rules(project):
        if not project.state.get("rules", _key(*rule)):
            project.state.put("rules", _key(*rule), {"rule": " ".join(rule), "since": time.time()})


def seconds(text):
    """The moment of a time as GitHub writes it."""
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def quiet(known, last, start):
    """The rules that refused nothing since `start`, and those that are newer than that. Pure.

    `known` has for each rule since when it is there, and `last` when it refused something last."""
    old = [r for r, since in known.items() if last.get(r, 0) < start and since <= start]
    new = [r for r, since in known.items() if last.get(r, 0) < start and since > start]
    return old, new


def report(project, pulls, count):
    """Says which rules had no effect on the last merged pull requests. It takes none out."""
    begin(project)
    if len(pulls) < count:
        print(f"rules without effect: too early to say, with {len(pulls)} of {count} merged pull requests")
        return
    known, last = {}, {}
    for rule in rules(project):
        name = " ".join(rule)
        known[name] = project.state.get("rules", _key(*rule))["since"]
        last[name] = max((p.get("effects", _key(*rule), {"at": 0})["at"] for p in _places(project)), default=0)
    old, new = quiet(known, last, min(seconds(p["createdAt"]) for p in pulls))
    print(f"rules that refused nothing since the first of these {len(pulls)} pull requests was opened: {len(old)}")
    for name in old:
        print(f"    {name}")
    if old:
        print(
            "Take one out if nobody misses it. One against rare and serious harm, such as a secret, stays although it is quiet"
        )
    if new:
        print(f"too new to say: {', '.join(new)}")
