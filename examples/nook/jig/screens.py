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


def _counted(what, names):
    """One line for many files of which nobody can read each name. Pure."""
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    return [f"{what}: {', '.join(names[:5])}{more}"] if names else []


def report(files):
    """What a person reads: `files` has for each name the rows before and after, or None. Pure."""
    seen, said, gone, colors = collections.defaultdict(list), [], [], []
    for name, (before, after) in sorted(files.items()):
        if after is None:
            gone.append(name)
            continue
        if before is None:
            said += [f"new: {name}", *["    " + row for row in after]]
            continue
        rows = changes(before, after)
        if not rows:
            colors.append(name)
        for pair in rows:
            seen[pair].append(name)
    said += _counted("gone", gone) + _counted("only the colors differ", colors)
    order = sorted(seen.items(), key=lambda it: (-len(it[1]), it[1][0]))
    for n, ((before, after), names) in enumerate(order[:MOST], 1):
        said.append(f"\n{n}. in {names[0]}" + (f" and {len(names) - 1} more" if len(names) > 1 else ""))
        said += ["  - " + row for row in before] + ["  + " + row for row in after]
    if len(order) > MOST:
        said.append(f"\n{len(order) - MOST} more differences are not shown: git diff $JIG_BASE HEAD -- {FOLDER}")
    return "\n".join(said)


def main():
    def git(*args, **more):
        return subprocess.run(["git", *args], capture_output=True, check=True, **more).stdout

    base = os.environ["JIG_BASE"]
    found = git("diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--", FOLDER).split(b"\0")[:-1]
    names = [name.decode() for name in found]
    # One Git reads them all, because one for each of thousands of files takes minutes.
    asked = [f"{commit}:{name}" for name in names for commit in (base, "HEAD")]
    out, texts = git("cat-file", "--batch", input="\n".join([*asked, ""]).encode()), []
    for _ in asked:
        head, _, out = out.partition(b"\n")
        if head.endswith(b" missing"):
            texts.append(None)
            continue
        size = int(head.split()[-1])
        texts.append(shown(out[:size].decode(errors="replace")))
        out = out[size + 1 :]
    print(report({n.removeprefix(FOLDER): (texts[2 * i], texts[2 * i + 1]) for i, n in enumerate(names)}))


if __name__ == "__main__":
    sys.exit(main())
