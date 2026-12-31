#!/usr/bin/env python3
"""Evidence for a change of nook from cloud sessions of Claude Code, on Linux.

cloud.py start DIR ISSUE [OF]
      pushes the commit of DIR to a branch try-*, and tries it in OF sessions (default 2)
cloud.py result FILE... [--tests EXPR]
      the command for `jig evidence`: takes in the last messages of these sessions, one file for
      each. If only tests were added since, the tests EXPR of nextest run here
cloud.py clean ISSUE
      deletes the branches try-ISSUE-* on GitHub, and names the sessions that can be deleted"""

import argparse
import concurrent.futures as cf
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
STATE = os.environ.get("JIG_STATE") or os.path.expanduser("~/.local/state/jig/github.com/yournook/nook")
TESTS = re.compile(r"(^|/)tests(/|\.rs$)")
WEAKENS = re.compile(r"^\+.*(ignore|should_panic|cfg|macro_rules|return|continue|break|exit|/\*)", re.M)


def run(args, cwd=None, ok=False):
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
    if done.returncode and not ok:
        sys.exit(f"{' '.join(args[:5])} failed: {(done.stderr or done.stdout).strip()[-600:]}")
    return done


def git(folder, *args, ok=False):
    return run(["git", "-C", folder, *args], ok=ok)


def out(folder, *args):
    return git(folder, *args).stdout.strip()


def only_adds_tests(numstat, patch):
    """Whether a change only adds lines to files with tests, and none that can make a test weaker."""
    rows = [line.split("\t") for line in numstat.splitlines() if line]
    return all(r[1] == "0" and TESTS.search(r[2]) for r in rows) and not WEAKENS.search(patch)


def suite(text):
    """What is wrong with the last message of a session for tests, or None."""
    if not re.search(r"== end", text):
        return "it has not ended"
    codes = re.findall(r"(clippy|tests) ended with (\d+)", text)
    if not any(k == "tests" for k, _ in codes):
        return "it does not say how the tests ended"
    return ", ".join(f"{k} ended with {c}" for k, c in codes if c != "0") or None


def ready(folder):
    if out(folder, "status", "--porcelain"):
        sys.exit("something is not committed")
    git(folder, "fetch", "-q", "origin")


def started(commit):
    return f"{STATE}/cloud/{commit}.tests-started"


PROMPT = """Run a long test and report its result. Change nothing in the repository: no commits, no pushes, no pull requests, no comments. Everything happens in /tmp.

1. Write the script below, exactly as it is, to /tmp/cloud-run.sh.
2. In the directory of the repository, start it in the background: `nohup bash /tmp/cloud-run.sh BRANCH SHARD main > /tmp/run.log 2>&1 &`
3. It can take an hour. Wait with foreground commands of about 9 minutes each (timeout 600000): `for n in $(seq 54); do grep -qE '^== end|^ERROR' /tmp/run.log && break; sleep 10; done; tail -n 3 /tmp/run.log`. Repeat that until the log has a line that begins with `== end`. Say nothing in between, and do not end your turn before that, because the machine is paused when you do.
4. If it stops before it has tried anything, correct only what the machine lacks, and start it again. Never leave out tests.
5. Your last message has, word for word: the lines that begin with "==", the lines with "ended with", and everything after "== output of what failed".

```bash
SCRIPT
```"""


def start(a):
    folder = os.path.abspath(os.path.expanduser(a.dir))
    ready(folder)
    if git(folder, "merge-base", "--is-ancestor", "origin/main", "HEAD", ok=True).returncode:
        sys.exit("merge main first")
    commit = out(folder, "rev-parse", "HEAD")
    name = f"{a.issue}-tests-{commit[:8]}"
    branch = f"try-{name}"
    with open(f"{HERE}/cloud-tests.sh") as f:
        script = f.read()
    os.makedirs(f"{STATE}/cloud", exist_ok=True)
    git(folder, "push", "origin", f"HEAD:refs/heads/{branch}")
    when = time.strftime("%m-%d %H:%M")

    def one(i):
        text = PROMPT.replace("BRANCH SHARD", f"{branch} {i}/{a.of}").replace("SCRIPT", script)
        file = f"{STATE}/cloud/{name}-{i}"
        with open(file + ".txt", "w") as f:
            f.write(text)
        title = f"#{a.issue} tests {when} {i + 1}/{a.of}"
        done = run([sys.executable, f"{HERE}/cloud-start.py", folder, file + ".txt", file + ".log", title], ok=True)
        return (re.findall(r"session_[A-Za-z0-9]+", done.stdout) or [None])[0]

    with cf.ThreadPoolExecutor(a.of) as pool:
        ids = list(pool.map(one, range(a.of)))
    with open(f"{STATE}/cloud/ids-{name}", "w") as f:
        f.writelines(f"{i} {s}\n" for i, s in enumerate(ids) if s)
    with open(started(commit), "w") as f:
        json.dump({"commit": commit, "of": a.of, "ids": ids}, f)
    for i, s in enumerate(ids):
        print(i, f"https://claude.ai/code/{s}" if s else "NOT STARTED")
    if None in ids:
        sys.exit(1)
    print("Write the last message of each to a file, as it is. Then: jig evidence tests DIR -- FILE...")


def result(a):
    folder = os.getcwd()
    ready(folder)
    commit = out(folder, "rev-parse", "HEAD")
    below = [commit, *out(folder, "rev-list", "--first-parent", "-n", "40", "HEAD^").split()]
    at = next((c for c in below if os.path.exists(started(c))), None)
    if not at:
        sys.exit("no cloud session was started for this commit or one below it: cloud.py start")
    if at != commit and not only_adds_tests(
        git(folder, "diff", "--no-renames", "--numstat", at, commit).stdout,
        git(folder, "diff", "--no-ext-diff", at, commit).stdout,
    ):
        sys.exit(f"more than new lines in tests has changed since {at[:8]}, so all of it has to run again")
    with open(started(at)) as f:
        of = json.load(f)["of"]
    files = [os.path.join(os.environ.get("JIG_CALLED_FROM", folder), f) for f in a.files]
    if len(set(files)) != of:
        sys.exit(f"{of} sessions were started, and {len(set(files))} messages given")
    texts = []
    for file in files:
        with open(file) as f:
            texts.append(f.read())
    if len(set(texts)) != of:
        sys.exit("two of the messages are the same")
    for file, text in zip(files, texts, strict=True):
        if suite(text):
            sys.exit(f"{file}: {suite(text)}")
    if at == commit:
        print(f"all pass on Linux in the cloud at {at[:8]}")
        return
    if not a.tests:
        sys.exit("tests were added since, so run them and give them as --tests")
    done = run(["cargo", "nextest", "run", "--workspace", "--locked", "-E", a.tests], cwd=folder, ok=True)
    if done.returncode:
        sys.exit("the new tests fail: " + done.stderr[-400:])
    print(f"all pass on Linux in the cloud at {at[:8]}, and {a.tests} here")


def clean(a):
    clone = os.path.dirname(HERE)
    ids = set()
    for file in glob.glob(f"{STATE}/cloud/ids-{a.issue}-*"):
        with open(file) as f:
            ids |= set(re.findall(r"session_\w+", f.read()))
    print(f"You can delete the {len(ids)} cloud sessions whose title begins with #{a.issue}.")
    lines = out(clone, "ls-remote", "origin", f"refs/heads/try-{a.issue}-*").splitlines()
    for line in lines:
        git(clone, "push", "origin", "--delete", line.split("refs/heads/")[1], ok=True)
    print(f"{len(lines)} try branches deleted")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    q = sub.add_parser("start")
    q.set_defaults(act=start)
    q.add_argument("dir")
    q.add_argument("issue", type=int)
    q.add_argument("of", type=int, nargs="?", default=2)
    q = sub.add_parser("result")
    q.set_defaults(act=result)
    q.add_argument("files", nargs="*")
    q.add_argument("--tests")
    q = sub.add_parser("clean")
    q.set_defaults(act=clean)
    q.add_argument("issue", type=int)
    a = p.parse_args()
    a.act(a)


if __name__ == "__main__":
    main()
