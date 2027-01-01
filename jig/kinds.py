"""What the kind of a piece of work promises about the tests, as far as a program can see it in any language."""

from collections import Counter

from .patterns import matches

# Work of these kinds changes nothing that anybody notices, so the tests of before have to stay.
KEEP = ("mechanical-change", "refactoring", "split-module")
# A person can agree to it all the same: `jig agree old-tests DIR`.
OLD_TESTS = "old-tests"


def of(project, branch):
    """The kind that somebody gave when the work began, or an empty text."""
    return project.state.get("claims", branch, {}).get("kind", "") if branch else ""


def about(entries, kind):
    """The entries of the settings that are about this kind of work. Pure."""
    return tuple(e for e in entries if (not e.kinds or kind in e.kinds) and kind not in e.not_kinds)


def lost(gone, added, tests):
    """The lines that files of tests had before and that are now in none of them, for each file. A line
    that moved to another file of tests, or that has another indentation, is not lost. Pure."""
    there = Counter(line.strip() for f, lines in added.items() if matches(f, tests) for line in lines)
    found = {}
    for file in sorted(f for f in gone if matches(f, tests)):
        for line in filter(None, map(str.strip, gone[file])):
            if there[line]:
                there[line] -= 1
            else:
                found.setdefault(file, []).append(line)
    return found


def lost_tests(project, git, kind, uncommitted=False):
    """The same for the change in a worktree, or nothing if its kind promises nothing."""
    if kind not in KEEP:
        return {}
    return lost(git.gone(uncommitted), git.added(uncommitted), project.settings.tests)


def shown(found):
    """These lines for a person. Pure."""
    return "\n".join(f"{file}\n" + "\n".join(f"  - {line}" for line in lines) for file, lines in found.items())
