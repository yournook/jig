"""The settings: `jig.toml` of a project, and `~/.config/jig/config.toml` of a person.

`parse_project` and `parse_person` get a text and return values, and touch nothing else."""

import re
import tomllib
from dataclasses import dataclass, field

from . import ways
from .run import Refused

STRINGS = [str]
FORBID = {
    "pattern": str,
    "files": STRINGS,
    "only": STRINGS,
    "in": STRINGS,
    "reason": str,
    "refuse": bool,
    "kinds": STRINGS,
    "not_kinds": STRINGS,
}
PROJECT = {
    "base": str,
    "tests": STRINGS,
    "work": {
        "max_tasks": int,
        "max_agents": int,
        "min_free_gb": int,
        "worktrees": str,
        "too_wide": STRINGS,
        "max_files": int,
        "require_milestone": bool,
        "goal_label": str,
    },
    "agent": {"name": str, "instructions": str, "tools": STRINGS, "timeout": str},
    "pull_request": {
        "auto_merge": (bool, STRINGS),
        "merge_method": str,
        "conflicts": str,
        "free_branches": STRINGS,
        "approved_in_nook": bool,
        "correction_lines": int,
    },
    "ci": {"ignore": STRINGS},
    "test": {"command": str, "not_built": str, "no_tests": str, "only": STRINGS, "share": STRINGS, "timeout": str},
    "queue": [{"name": str, "slots": int}],
    "check": [
        {
            "name": str,
            "command": str,
            "only": STRINGS,
            "if_added": str,
            "timeout": str,
            "kinds": STRINGS,
            "not_kinds": STRINGS,
        }
    ],
    "evidence": [
        {
            "name": str,
            "command": str,
            "belongs_to": str,
            "only": STRINGS,
            "how": str,
            "timeout": str,
            "person": bool,
            "kinds": STRINGS,
            "not_kinds": STRINGS,
        }
    ],
    "forbid": [FORBID],
}
PERSON = {
    "language": str,
    "rules": str,
    "agent": {"command": str, "model": str, "child": str},
    "forbid": [FORBID],
}
TESTS = (
    "**/test/**",
    "**/tests/**",
    "**/tests.*",
    "**/testdata/**",
    "**/__snapshots__/**",
    "**/__fixtures__/**",
    "**/spec/**",
    "**/__tests__/**",
    "**/test_*.*",
    "**/*_test.*",
    "**/*_spec.*",
    "**/*.test.*",
    "**/*.spec.*",
)
PLACES = ("change", "commit", "pull_request")


@dataclass(frozen=True)
class Forbid:
    """A text or files that a change, a commit message, or a pull request may not have."""

    reason: str
    pattern: re.Pattern | None = None
    files: tuple = ()
    only: tuple = ()
    places: tuple = ("change",)
    refuse: bool = True
    kinds: tuple = ()
    not_kinds: tuple = ()


@dataclass(frozen=True)
class Check:
    """A command that has to end with 0 before an agent is finished and before a pull request."""

    name: str
    command: str
    only: tuple = ()
    if_added: re.Pattern | None = None
    seconds: int = 1800
    kinds: tuple = ()
    not_kinds: tuple = ()


@dataclass(frozen=True)
class Evidence:
    """What has to be on record before a pull request: a command that ended with 0, or a note."""

    name: str
    command: str = ""
    belongs_to: str = "commit"
    only: tuple = ()
    how: str = ""
    seconds: int = 7200
    person: bool = False
    kinds: tuple = ()
    not_kinds: tuple = ()


# What says in the usual languages that a test did not even start. It has to be the words of the compiler or of
# the runner. A word such as `SyntaxError` alone can be the fault that a test shows.
NOT_BUILT = (
    r"(?im)could not compile|\berror\[E\d+\]|\berror (?:TS|CS)\d+|\[(?:build|setup) failed\]|\bcompilation (?:failed|failure|error)"
    r"|^\S+:\d+:\d+: (?:fatal )?error: |^e: \S+\.kts?|undefined reference to|Failed to import test module|errors? during collection"
    r"|Cannot find (?:module|package) '|does not provide an export named|cannot load such file|command not found|: not found$"
)
# What says that there was no test to run.
NO_TESTS = r"(?im)\bno tests ran\b|^Ran 0 tests\b|\bno tests? (?:files? )?found\b|\bno tests to run\b"


@dataclass(frozen=True)
class Test:
    """The command that runs the tests which belong to the files that it gets as arguments."""

    command: str
    not_built: re.Pattern
    no_tests: re.Pattern
    only: tuple = ()
    share: tuple = ()
    seconds: int = 1800


REVIEW = Evidence(
    "review",
    belongs_to="patch",
    how="let an agent that did not write the change review it, and correct what is real",
)


@dataclass(frozen=True)
class Settings:
    """What `jig.toml` says, with the defaults for what it leaves out."""

    base: str = ""
    tests: tuple = TESTS
    test: Test | None = None
    max_tasks: int = 3
    max_agents: int = 3
    min_free_gb: int = 10
    worktrees: str = ""
    too_wide: tuple = ()
    # In three histories, more than this saved few names and made many more changes wait that shared no file:
    # "How wide a claim may be" in docs/commands.md has the numbers.
    max_files: int = 30
    require_milestone: bool = False
    goal_label: str = ""
    agent_name: str = ""
    instructions: str = ""
    tools: tuple = ()
    agent_timeout: str = ""
    auto_merge: bool | tuple = False
    merge_method: str = "merge"
    conflicts: str = "mine"
    free_branches: tuple = ()
    approved_in_nook: bool = False
    correction_lines: int = 100
    ci_ignore: tuple = ()
    queue: tuple = ()  # Pairs of a kind of heavy command and how many of it run at once.
    checks: tuple = ()
    evidence: tuple = (REVIEW,)
    forbid: tuple = ()
    left_to_nook: tuple = ()
    checks_from_gates: bool = False


@dataclass(frozen=True)
class Person:
    """What `config.toml` of the person says."""

    language: str = "English"
    rules: str = ""
    command: str = ""
    model: str = ""
    child: str = "of a general type, with a model that is strong enough for the job"
    forbid: tuple = field(default=())


def _type_name(kind):
    if isinstance(kind, tuple):
        return " or ".join(_type_name(k) for k in kind)
    if isinstance(kind, list):
        return "a list of texts" if kind == STRINGS else "a list of tables, written with [[ ]]"
    if isinstance(kind, dict):
        return "a table"
    return {str: "a text", int: "a whole number", bool: "true or false"}[kind]


def _fits(value, kind):
    if isinstance(kind, tuple):
        return any(_fits(value, k) for k in kind)
    if isinstance(kind, list):
        inner = dict if isinstance(kind[0], dict) else kind[0]
        return isinstance(value, list) and all(isinstance(v, inner) for v in value)
    if isinstance(kind, dict):
        return isinstance(value, dict)
    return isinstance(value, kind) and not (kind is int and isinstance(value, bool))


def validate(data, schema, file, where=""):
    """Refuses the first key that is not known or has a value of the wrong type, by its name."""
    for key, value in data.items():
        name = where + key
        if key not in schema:
            raise Refused(f"{file}: the key `{name}` is not known. Known here: {', '.join(sorted(schema))}")
        kind = schema[key]
        if not _fits(value, kind):
            raise Refused(f"{file}: `{name}` has to be {_type_name(kind)}")
        if isinstance(kind, dict):
            validate(value, kind, file, name + ".")
        elif isinstance(kind, list) and isinstance(kind[0], dict):
            for n, entry in enumerate(value, 1):
                validate(entry, kind[0], file, f"{name}[{n}].")


def _load(text, schema, file):
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Refused(f"{file} is no valid TOML: {e}") from e
    validate(data, schema, file)
    return data


def seconds(text, name, file):
    """The seconds of a time such as `90s`, `30m`, or `2h`."""
    m = re.fullmatch(r"([1-9]\d*)\s*([smh])", text.strip())
    if not m:
        raise Refused(f"{file}: `{name}` has to be a time such as 90s, 30m, or 2h")
    return int(m[1]) * {"s": 1, "m": 60, "h": 3600}[m[2]]


def _regex(text, name, file):
    try:
        # `^` and `$` are the ends of a line, also in a message of several lines.
        return re.compile(text, re.M)
    except re.error as e:
        raise Refused(f"{file}: `{name}` is no valid regular expression: {e}") from e


def _one_of(value, choices, name, file):
    if value not in choices:
        raise Refused(f"{file}: `{name}` has to be one of {', '.join(choices)}")
    return value


def _named(entries, table, file):
    names = [e.get("name", "") for e in entries]
    for n, name in enumerate(names, 1):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
            raise Refused(f"{file}: `{table}[{n}].name` has to be letters, digits, - and _")
        if name in names[: n - 1]:
            raise Refused(f"{file}: two entries of `{table}` have the name {name}")


def _kinds(entry, name, file):
    """Which kinds of work an entry is about, and which it is not about."""
    if "kinds" in entry and "not_kinds" in entry:
        raise Refused(f"{file}: `{name}` has both `kinds` and `not_kinds`. One of them says it all")
    for key in ("kinds", "not_kinds"):
        for kind in entry.get(key, ()):
            _one_of(kind, ways.names(), f"{name}.{key}", file)
    return tuple(entry.get("kinds", ())), tuple(entry.get("not_kinds", ()))


def _forbid(entries, file):
    out = []
    for n, e in enumerate(entries, 1):
        name = f"forbid[{n}]"
        if ("pattern" in e) == ("files" in e):
            raise Refused(f"{file}: `{name}` needs either `pattern` or `files`")
        if not e.get("reason"):
            raise Refused(f"{file}: `{name}.reason` is missing. It is what the agent gets to read")
        places = tuple(e.get("in", ["change"]))
        for place in places:
            _one_of(place, PLACES, f"{name}.in", file)
        if "files" in e and places != ("change",):
            raise Refused(f"{file}: `{name}.files` is only about a change, so leave out `in`")
        pattern = _regex(e["pattern"], f"{name}.pattern", file) if "pattern" in e else None
        out.append(
            Forbid(
                e["reason"],
                pattern,
                tuple(e.get("files", ())),
                tuple(e.get("only", ())),
                places,
                e.get("refuse", True),
                *_kinds(e, name, file),
            )
        )
    return tuple(out)


def gates(nook_text, file="nook.toml"):
    """The gates of a `nook.toml`, as pairs of name and command, and their time limits."""
    try:
        found = tomllib.loads(nook_text).get("gate", [])
    except tomllib.TOMLDecodeError as e:
        raise Refused(f"{file} is no valid TOML: {e}") from e
    return [
        Check(
            re.sub(r"[^A-Za-z0-9_-]", "-", str(g.get("name", "gate"))),
            g["command"],
            seconds=seconds(g["timeout"], "gate.timeout", file) if "timeout" in g else 1800,
        )
        for g in found
        if "command" in g
    ]


def _checks(entries, file):
    found = []
    for n, c in enumerate(entries, 1):
        name = f"check[{n}]"
        if not c.get("command"):
            raise Refused(f"{file}: `{name}.command` is missing")
        found.append(
            Check(
                c["name"],
                c["command"],
                tuple(c.get("only", ())),
                _regex(c["if_added"], f"{name}.if_added", file) if "if_added" in c else None,
                seconds(c.get("timeout", "30m"), f"{name}.timeout", file),
                *_kinds(c, name, file),
            )
        )
    return tuple(found)


def _evidence(entries, file):
    found = []
    for n, e in enumerate(entries, 1):
        name = f"evidence[{n}]"
        if e["name"] in ("no-test", "old-tests") or e["name"].startswith("check-"):
            raise Refused(f"{file}: `{name}.name`: jig uses {e['name']} itself")
        if "belongs_to" not in e:
            raise Refused(f"{file}: `{name}.belongs_to` is missing: commit, patch, or files")
        if (e["belongs_to"] == "files" or e.get("person")) and not e.get("only"):
            raise Refused(f"{file}: `{name}.only` is missing: it says which files this is about")
        if e.get("person") and not e.get("command"):
            raise Refused(f"{file}: `{name}.command` is missing: it shows the person what to agree to")
        found.append(
            Evidence(
                e["name"],
                e.get("command", ""),
                _one_of(e["belongs_to"], ("commit", "patch", "files"), f"{name}.belongs_to", file),
                tuple(e.get("only", ())),
                e.get("how", ""),
                seconds(e.get("timeout", "2h"), f"{name}.timeout", file),
                e.get("person", False),
                *_kinds(e, name, file),
            )
        )
    return tuple(found)


def _test(entry, file):
    if entry is None:
        return None
    if not entry.get("command"):
        raise Refused(f"{file}: `test.command` is missing")
    return Test(
        entry["command"],
        _regex(entry.get("not_built", NOT_BUILT), "test.not_built", file),
        _regex(entry.get("no_tests", NO_TESTS), "test.no_tests", file),
        tuple(entry.get("only", ())),
        tuple(entry.get("share", ())),
        seconds(entry.get("timeout", "30m"), "test.timeout", file),
    )


def _queue(entries, file):
    for n, q in enumerate(entries, 1):
        if q.get("slots", 0) < 1:
            raise Refused(f"{file}: `queue[{n}].slots` has to be 1 or more")
    return tuple((q["name"], q["slots"]) for q in entries)


# The least that a number may be.
LEAST = {"max_tasks": 1, "max_agents": 1, "max_files": 1, "min_free_gb": 0, "correction_lines": 0}


def _plain(table, name, renamed, file):
    """The keys of one table that go into the settings as they are, with those in `renamed` under another name."""
    for key, value in table.items():
        if key in LEAST and value < LEAST[key]:
            raise Refused(f"{file}: `{name}.{key}` is too small")
    return {renamed.get(key, key): tuple(value) if isinstance(value, list) else value for key, value in table.items()}


def parse_project(text, nook_text="", file="jig.toml"):
    """The settings in the text of a `jig.toml`. Without checks in it, those are the gates of
    `nook.toml`, but for the gates that need what only nook can give them."""
    data = _load(text, PROJECT, file)
    agent, pull = data.get("agent", {}), data.get("pull_request", {})
    for table in ("check", "evidence", "queue"):
        _named(data.get(table, []), table, file)
    if "timeout" in agent:
        seconds(agent["timeout"], "agent.timeout", file)
    _one_of(pull.get("merge_method", "merge"), ("merge", "squash", "rebase"), "pull_request.merge_method", file)
    _one_of(pull.get("conflicts", "mine"), ("mine", "all", "none"), "pull_request.conflicts", file)
    from_nook = [] if "check" in data else gates(nook_text)
    found = {
        **_plain(data.get("work", {}), "work", {}, file),
        **_plain(agent, "agent", {"name": "agent_name", "timeout": "agent_timeout"}, file),
        **_plain(pull, "pull_request", {}, file),
        **_plain(data.get("ci", {}), "ci", {"ignore": "ci_ignore"}, file),
        "test": _test(data.get("test"), file),
        "queue": _queue(data.get("queue", []), file),
        "checks": _checks(data.get("check", []), file) or tuple(g for g in from_nook if "NOOK_" not in g.command),
        "left_to_nook": tuple(g.name for g in from_nook if "NOOK_" in g.command),
        "checks_from_gates": "check" not in data,
        "forbid": _forbid(data.get("forbid", []), file),
    }
    if "base" in data:
        found["base"] = data["base"]
    if "tests" in data:
        found["tests"] = tuple(data["tests"])
    if "evidence" in data:
        found["evidence"] = _evidence(data["evidence"], file)
    return Settings(**found)


GOALS = ".jig/goals.md"
GOAL_LINES, GOAL_SIGNS = 40, 4000


def parse_goals(text, file=GOALS):
    """What counts in a project, in order, or an empty text for a draft that nobody has filled in.
    Comments of HTML are only for those who edit the file."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) > GOAL_LINES or len(text) > GOAL_SIGNS:
        raise Refused(
            f"{file} has {len(lines)} lines and {len(text)} signs, and at most {GOAL_LINES} and {GOAL_SIGNS} are read. "
            "What does not decide anything goes"
        )
    if re.search(r"<[a-z][^<>\n]* [^<>\n]*>", text):
        return ""
    goals = re.split(r"(?m)^\d+\. ", text)[1:]
    if not goals:
        raise Refused(f"{file} has no goals: write them as `1. `, `2. `, with the most important one first")
    for n, goal in enumerate(goals, 1):
        if "seen by:" not in goal.lower():
            raise Refused(f"{file}: goal {n} does not say how one sees that it is reached: `Seen by: ...`")
    return text


def parse_person(text, file="config.toml"):
    """The settings in the text of the `config.toml` of a person."""
    data = _load(text, PERSON, file)
    agent, plain = data.get("agent", {}), Person()
    return Person(
        language=data.get("language", plain.language),
        rules=data.get("rules", ""),
        command=agent.get("command", ""),
        model=agent.get("model", ""),
        child=agent.get("child", plain.child),
        forbid=_forbid(data.get("forbid", []), file),
    )
