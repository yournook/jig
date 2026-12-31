"""Shows what a change makes of the screens: each different row once, before and after, with a number."""

import collections
import difflib
import os
import subprocess
import sys

FOLDER = "crates/nook-tui/tests/golden/"
MOST = 40


def shown(text):
    """The rows of a golden file, without the looks below them. Pure."""
    return text.partition("\n--- looks\n")[0].splitlines()


def changes(before, after):
    """The rows that differ, as pairs of tuples of rows. Pure."""
    found = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
    return [(tuple(before[a:b]), tuple(after[c:d])) for kind, a, b, c, d in found if kind != "equal"]


def report(files):
    """What a person reads: `files` has for each name the rows before and after, or None. Pure."""
    seen, said = collections.defaultdict(list), []
    for name, (before, after) in sorted(files.items()):
        if before is None or after is None:
            said.append(f"{'new' if before is None else 'gone'}: {name}")
            said += [] if after is None else ["    " + row for row in after]
            continue
        rows = changes(before, after)
        if not rows:
            said.append(f"only the colors differ: {name}")
        for pair in rows:
            seen[pair].append(name)
    order = sorted(seen.items(), key=lambda it: (-len(it[1]), it[1][0]))
    for n, ((before, after), names) in enumerate(order[:MOST], 1):
        said.append(f"\n{n}. in {names[0]}" + (f" and {len(names) - 1} more" if len(names) > 1 else ""))
        said += ["  - " + row for row in before] + ["  + " + row for row in after]
    if len(order) > MOST:
        said.append(f"\n{len(order) - MOST} more differences are not shown: git diff $JIG_BASE HEAD -- {FOLDER}")
    return "\n".join(said)


def main():
    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout

    base = os.environ["JIG_BASE"]
    names = git("diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--", FOLDER).split("\0")[:-1]

    def rows(commit, name):
        there = git("ls-tree", commit, "--", name)
        return shown(git("show", f"{commit}:{name}")) if there else None

    print(report({n.removeprefix(FOLDER): (rows(base, n), rows("HEAD", n)) for n in names}))


if __name__ == "__main__":
    sys.exit(main())
