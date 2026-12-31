"""Paths and patterns. Nothing in here reads or writes anything."""

import re
from functools import cache


@cache
def _regex(pattern):
    out, i = "", 0
    pattern = pattern.strip("/")
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    below = "" if "*" in pattern.rsplit("/", 1)[-1] else "(?:/.*)?"
    return re.compile(out + below, re.S)


def matches(path, patterns):
    """Whether a path fits one of the patterns. The rules are those of nook: `**` goes over
    folders and `*` does not, and a pattern whose last part has no `*` also has everything below it."""
    return any(_regex(p).fullmatch(path) for p in patterns)


def name_matches(name, patterns):
    """Whether a name, such as that of a branch, fits one of the patterns. Only `*` is special."""
    return any(re.fullmatch(".*".join(map(re.escape, p.split("*"))), name, re.S) for p in patterns)


def same_place(a, b):
    """Whether two paths, each a file or a folder, can be changed by the same change."""
    a, b = a.strip("/"), b.strip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def shared(mine, theirs):
    """The paths of `theirs` that `mine` can change too."""
    return sorted({t for t in theirs if any(same_place(m, t) for m in mine)})


def outside(files, touches):
    """The files that nobody said the work would change."""
    return sorted(f for f in files if not matches(f, touches))
