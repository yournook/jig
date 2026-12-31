"""Runs the tests of nook that belong to the files which it gets as arguments: `test.py FILE...`

A file of code stands for the tests of its module and of those below it, and a file of tests for those in it.
The files that are gone are in JIG_DELETED, and stand for the module above them. If no test belongs to any of the
files, it says `no tests ran`."""

import os
import subprocess
import sys
from pathlib import Path


def about(file, in_one):
    """The package of a file and a filter of nextest for the tests that belong to it, or None. Pure.

    `in_one` says whether the tests in `tests/` of a package are one program."""
    parts = Path(file).with_suffix("").parts
    if len(parts) < 4 or parts[0] != "crates" or not file.endswith(".rs"):
        return None
    package, place, module = parts[1], parts[2], list(parts[3:])
    if module[-1] == "mod":
        module.pop()
    if place not in ("src", "tests") or not module:
        return None
    if module in (["lib"], ["main"]) or place == "tests" and module[0] in ("all", "common"):
        # Everything in the package can depend on it.
        return package, f"package({package})"
    if place == "tests" and not in_one(package):
        return package, f"(package({package}) & binary({module[0]}))"
    kind = "kind(test)" if place == "tests" else "not kind(test)"
    return package, f"(package({package}) & {kind} & test(/^{'::'.join(module)}(::|$)/))"


def in_one(package):
    return 'name = "all"' in Path("crates", package, "Cargo.toml").read_text()


def above(file):
    """The file of the module above one that is gone. Pure."""
    parent = str(Path(file).parent)
    return f"{parent}/lib.rs" if Path(parent).name in ("src", "tests") else f"{parent}.rs"


def main(files):
    files = [*files, *(above(f) for f in os.environ.get("JIG_DELETED", "").split("\n") if f)]
    found = [x for x in (about(f, in_one) for f in files) if x]
    if not found:
        print("no tests ran: none belongs to these files")
        return 0
    packages = sorted({p for p, _ in found})
    command = ["cargo", "nextest", "run", "--locked", "--no-fail-fast"]
    command += [x for p in packages for x in ("-p", p)] + ["-E", " | ".join(sorted({f for _, f in found}))]
    return subprocess.run(command).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
