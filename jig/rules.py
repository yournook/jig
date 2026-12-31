"""What a change, a commit message, and a pull request may not have. Decisions on plain values."""

import re
from collections import Counter

from .patterns import matches


def hits(rule, added, gone=None):
    """The files with an added line that has the forbidden text. A line that only moved, from another place
    where it was forbidden too, is not new."""

    def lines(change):
        return [
            (f, line.strip())
            for f, some in change.items()
            if not rule.only or matches(f, rule.only)
            for line in some
            if rule.pattern.search(line)
        ]

    moved, found = Counter(line for _, line in lines(gone or {})), set()
    for f, line in lines(added):
        if moved[line]:
            moved[line] -= 1
        else:
            found.add(f)
    return sorted(found)


def in_change(rules, files, added, gone=None):
    """What is wrong with a change, as pairs of text and whether that refuses it."""
    found = []
    for r in rules:
        if "change" not in r.places:
            continue
        bad = sorted(f for f in files if matches(f, r.files)) if r.files else hits(r, added, gone)
        if bad:
            more = f" and {len(bad) - 3} more" if len(bad) > 3 else ""
            found.append((f"{', '.join(bad[:3])}{more}: {r.reason}", r.refuse))
    return found


def in_commits(rules, messages):
    """The same for commit messages, given as pairs of a short name and the text."""
    return [
        (f"the message of commit {name}: {r.reason}", r.refuse)
        for name, text in messages
        for r in rules
        if "commit" in r.places and r.pattern.search(text)
    ]


def in_pull_request(rules, title, body):
    """The same for the title and the text of a pull request."""
    return [
        (f"the text of the pull request: {r.reason}", r.refuse)
        for r in rules
        if "pull_request" in r.places and r.pattern.search(f"{title}\n{body}")
    ]


MARKS = re.compile(r"<{7}( |$)"), re.compile(r">{7}( |$)")


def marks(added):
    """The same for the marks that Git leaves in a conflict."""
    found = sorted(f for f, lines in added.items() if all(any(m.match(line) for line in lines) for m in MARKS))
    return [(f"{f}: a mark of a merge conflict is left", True) for f in found]


def needs(entry, files, added):
    """Whether a check or a piece of evidence is about this change."""
    if entry.only and not any(matches(f, entry.only) for f in files):
        return False
    pattern = getattr(entry, "if_added", None)
    if pattern is None:
        return bool(files)
    return any(
        pattern.search(line) for f, lines in added.items() if not entry.only or matches(f, entry.only) for line in lines
    )
