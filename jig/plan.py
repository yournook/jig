"""The plan: which issues there are, what each one changes, and what has to come first. A program can say
whether that fits together, and what comes next."""

import shlex
import tomllib

from . import overlap, ways
from .patterns import shared
from .project import now
from .run import Refused, each, read_file
from .settings import Settings

WORD = "NOT PLANNED"
SHAPE = {"number": int, "kind": str, "touches": list, "after": list, "alone": bool}
EXAMPLE = '[[issue]] with `number = 12`, `kind = "feature"`, `touches = ["src/upload"]`, and maybe `after = [11]` and `alone = true`'


def parse(text):
    """The issues in the text of a plan, in its order. It refuses with everything that has the wrong form. Pure."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Refused(f"{WORD}: it is no valid TOML: {e}") from e
    entries, wrong = data.get("issue", []), []
    if set(data) != {"issue"} or not isinstance(entries, list):
        raise Refused(f"{WORD}: a plan has nothing but {EXAMPLE}")
    for n, e in enumerate(entries, 1):
        bad = [k for k, v in e.items() if not isinstance(v, SHAPE.get(k, ()))]
        bad += [
            k
            for k, of in (("touches", str), ("after", int))
            if k not in bad and any(not isinstance(x, of) for x in e.get(k, []))
        ]
        bad += [k for k in ("number", "kind", "touches") if not e.get(k) and k not in bad]
        wrong += [
            f"{WORD}: issue {e.get('number', f'at place {n}')}: `{k}` is missing or wrong. An entry is {EXAMPLE}"
            for k in bad
        ]
    if wrong:
        raise Refused("\n".join(wrong))
    keys = ("number", "kind", "touches")
    return [
        {**{k: e[k] for k in keys}, "after": e.get("after", []), **({"alone": True} if e.get("alone") else {})}
        for e in entries
    ]


def before(issues):
    """For each issue all that come before it, also in more than one step, and the issues of a circle. Pure."""
    direct = {i["number"]: set(i["after"]) for i in issues}
    found = {n: set(of) for n, of in direct.items()}
    for _ in direct:
        for of in found.values():
            of |= {x for n in of for x in found.get(n, ())}
    return found, sorted(n for n, of in found.items() if n in of)


def wrong(issues, tracked, too_wide=(), most=Settings.max_files):
    """Everything in a plan that does not fit together. Pure."""
    said, numbers = [], [i["number"] for i in issues]
    earlier, circle = before(issues)
    by = {i["number"]: i for i in issues}
    said += [f"#{n} is there twice" for n in sorted({n for n in numbers if numbers.count(n) > 1})]
    if circle:
        said.append(f"{', '.join(f'#{n}' for n in circle)} wait for each other in a circle")
    for i in issues:
        n = i["number"]
        if i["kind"] not in ways.names():
            said.append(f"#{n}: there is no kind {i['kind']}. There are: {', '.join(ways.names())}")
        said += [f"#{n}: it comes after #{a}, which is not in the plan" for a in i["after"] if a not in by]
        # A folder that an earlier issue makes is not there yet.
        there = [*tracked, *(t.strip("/") + "/new" for a in earlier[n] if a in by for t in by[a]["touches"])]
        path = overlap.check_paths(i["touches"], there, too_wide, most, i.get("alone"))
        if path:
            said.append(f"#{n}: {path}")
        beside = [
            b["number"]
            for b in issues
            if n != b["number"] and n not in earlier[b["number"]] and b["number"] not in earlier[n]
        ]
        if i.get("alone") and beside:
            said.append(
                f"#{n} works alone, and {', '.join(f'#{b}' for b in beside)} may run at the same time: put each before or behind it with `after`"
            )
    for x, a in enumerate(issues):
        for b in issues[x + 1 :]:
            m, n = a["number"], b["number"]
            both = shared(a["touches"], b["touches"]) if not a.get("alone") and not b.get("alone") else ()
            if both and m != n and m not in earlier[n] and n not in earlier[m]:
                said.append(
                    f"#{m} and #{n} may run at the same time, and both change {' '.join(both[:4])}: give #{n} `after = [{m}]`, or make them one"
                )
    return said


def waves(issues):
    """The issues in rows: each row can begin when the one before it is merged. Pure."""
    left, done, found = list(issues), set(), []
    while left:
        row = [i for i in left if set(i["after"]) <= done]
        if not row:
            raise Refused(f"{WORD}: some issues wait for each other in a circle")
        found.append(row)
        done |= {i["number"] for i in row}
        left = [i for i in left if i not in row]
    return found


def ready(issues, closed, at_work):
    """The issues that can begin: everything before them is closed, and nobody works on them. Pure."""
    return [i for i in issues if i["number"] not in closed | at_work and set(i["after"]) <= closed]


def command(issue, begin=""):
    """The command that begins an issue. `begin` is its first words, if it is no task of nook. Pure."""
    alone = " --alone" if issue.get("alone") else ""
    begin = begin or f"start {issue['number']}"
    return f"jig {begin} --kind {issue['kind']}{alone} --touches {shlex.join(issue['touches'])}"


def current(project):
    """The plan that was accepted last, or no issues."""
    return project.state.get("lead", "plan", {"issues": []})["issues"]


def seen(project, issues):
    """What GitHub says about each of these issues, or a text that says why nobody knows."""

    def ask(number):
        try:
            return project.github.issue(number)
        except Refused as e:
            return str(e)[-160:]

    return dict(each(ask, [i["number"] for i in issues]))


def plan(project, file=None, off=False, left=()):
    """Checks a plan and keeps it, or shows the one that is there."""
    if off:
        project.state.remove("lead", "plan")
        print("there is no plan anymore")
        return
    issues = parse(read_file(file)) if file else current(project)
    if not issues:
        raise Refused(f"{WORD}: there is no plan. Write a file with {EXAMPLE}, and give it")
    known = seen(project, issues)
    if file:
        project.git.fetch()
        bad = wrong(issues, project.git.tracked(), project.settings.too_wide, project.settings.max_files)
        for i in issues:
            of = known[i["number"]]
            if isinstance(of, str):
                bad.append(f"#{i['number']}: GitHub does not give it: {of}")
            elif project.settings.require_milestone and not of["milestone"]:
                bad.append(f"#{i['number']}: it has no milestone")
        if bad:
            raise Refused("\n".join(f"{WORD}: {b}" for b in bad))
        project.state.put("lead", "plan", {"issues": issues, "when": now()})
    for n, row in enumerate(waves(issues), 1):
        print(f"wave {n}")
        for i in row:
            of = known[i["number"]]
            state = "nobody knows its state" if isinstance(of, str) else f"{of['state'].lower()}  {of['title']}"
            print(f"  #{i['number']} {i['kind']}: {state}")
    rest = [n for n in left if n not in known]
    if rest:
        print(f"NOTE: the goal has these too, and the plan does not: {' '.join(f'#{n}' for n in rest)}")
