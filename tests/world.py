"""A small world for the tests: a home, a repository with its remote, and a `gh` and a `nook` that only
pretend. Nothing in here touches what is real."""

import atexit
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jig import choose, nook, project, ship  # noqa: E402
from jig.cli import main  # noqa: E402

NOOK_TOML = """\
[[agent]]
name = "claude"
kind = "claude-code"
command = "claude"
sandbox = true
args = ["--print", "--tools", "Read,Bash", "--allowedTools", "Bash(python3 *)", "--", "{prompt}"]
interactive_args = ["--", "{prompt}"]
timeout = "1h"

[[gate]]
name = "test"
command = "python3 -m unittest -q"
timeout = "5m"

[[gate]]
name = "changed"
command = 'test -s "$NOOK_DIFF"'
"""

FAKE = """\
#!{python} -IS
import fcntl, json, os, subprocess, sys
WORLD = {world!r}
# Several run at the same time, and each reads the file, changes it, and writes it.
lock = open(WORLD + ".lock", "w"); fcntl.flock(lock, fcntl.LOCK_EX)
args = sys.argv[1:]
w = json.load(open(WORLD))
def save():
    # The test itself reads it too, and may not see a file that is written by half.
    new = WORLD + str(os.getpid())
    with open(new, "w") as f: json.dump(w, f, indent=1)
    os.replace(new, WORLD)
def opt(name, default=None): return args[args.index(name) + 1] if name in args else default
def git(d, *a, check=True): return subprocess.run(["git", "-C", d, *a], check=check, capture_output=True, text=True)
def fail(text): print(text, file=sys.stderr); sys.exit(1)
w["calls"].append([os.path.basename(sys.argv[0]), *args]); save()
def new_pull(branch, commit, title="t"):
    old = next((p for p in w["pulls"] if p["headRefName"] == branch and p["state"] == "OPEN"), None)
    if old: old["headRefOid"] = commit
    else:
        w["pulls"].append(dict(number=100 + len(w["pulls"]), headRefName=branch, headRefOid=commit, state="OPEN",
            baseRefName="main", author=dict(login="me"), files=[], statusCheckRollup=[], mergeable="MERGEABLE",
            reviewDecision="", title=title, createdAt="2030-01-01T00:00:00Z"))
    save()
"""

GH = (
    FAKE
    + """
which = args[2] if len(args) > 2 else ""
if args[:2] == ["issue", "view"]:
    if which not in w["issues"]: fail("no issue")
    print(json.dumps(w["issues"][which]))
elif args[:2] == ["issue", "list"]:
    print(json.dumps([i for i in w["issues"].values() if i["state"] == "OPEN" and (i["milestone"] or {{}}).get("title") == opt("--milestone")]))
elif args[:2] == ["issue", "edit"]:
    w["issues"][which]["body"] = open(opt("--body-file")).read(); save()
elif args[:2] == ["pr", "list"]:
    print(json.dumps([p for p in w["pulls"] if p["state"] == opt("--state").upper()][:int(opt("--limit"))]))
elif args[:2] == ["pr", "view"]:
    found = [p for p in w["pulls"] if which in (str(p["number"]), p["headRefName"])]
    print(json.dumps(found[-1])) if found else fail("no pull request")
elif args[:2] == ["pr", "create"]:
    new_pull(opt("--head"), git(w["origin"], "rev-parse", opt("--head")).stdout.strip(), opt("--title")); print("https://example.com/pull")
elif args[:2] in (["pr", "edit"], ["pr", "merge"]): pass
elif args[:2] == ["run", "list"]: print(json.dumps(w["main_runs"]))
elif args[:2] == ["run", "rerun"]: pass
elif args[0] == "api":
    if args[-1] == "--allow-escape-sequences":
        if w["old_gh"]: fail("unknown flag: --allow-escape-sequences")
        args.pop()
    path = args[-1]
    if path == "user": print(json.dumps(dict(login="me")))
    elif "head_sha=" in path:
        print(json.dumps(dict(workflow_runs=[r for of in w["runs"].values() for r in of if r["head_sha"] == path.split("head_sha=")[1]])))
    elif "/actions/runs?" in path: print(json.dumps(dict(workflow_runs=w["runs"].get(path.split("branch=")[1], []))))
    elif path.endswith("/logs"):
        log = w["logs"].get(path.split("/")[-2], "HTTP 404")
        fail("gh: " + log) if log.startswith("HTTP") else print(log)
    elif path.split("/")[-2] == "runs": print(json.dumps(w["run"][path.split("/")[-1]]))
    elif "/jobs" in path: print(json.dumps(dict(jobs=w["jobs"].get(path.split("/")[-2], []))))
    else: print(json.dumps(w["authors"][path.split("/")[-1]]))
else: fail("the fake gh does not know " + " ".join(args))
"""
)

NOOK = (
    FAKE
    + """
def push(t):
    global w
    # The hook can ask nook during the push, so nothing may be locked meanwhile.
    fcntl.flock(lock, fcntl.LOCK_UN)
    done = git(t["worktree"], "push", "origin", t["commit"] + ":refs/heads/" + t["branch"], check=False)
    fcntl.flock(lock, fcntl.LOCK_EX)
    w = json.load(open(WORLD)); t = next(x for x in w["tasks"] if x["id"] == t["id"])
    t["push_said"] = done.stderr
    if done.returncode == 0: new_pull(t["branch"], t["commit"])
    save()
if args[0] == "status":
    if args[1] == "--json": print(json.dumps(dict(version=2, tasks=[{{k: t[k] for k in ("id", "branch", "state")}} for t in w["tasks"]])))
    else: print(json.dumps(dict(version=2, task=next(t for t in w["tasks"] if t["id"] == int(args[1])))))
elif args[0] == "run":
    n = len(w["tasks"]) + 1; branch = "task-" + str(n); folder = os.path.join(w["home"], ".nook", "worktrees", branch)
    git(os.getcwd(), "worktree", "add", "-q", "--no-track", "-b", branch, folder, "main")
    w["tasks"].append(dict(id=n, branch=branch, state="running", worktree=folder, commit=None, checks=[], prompt=args[-1], decision=None,
        pull_request=None, issue=dict(number=int(opt("--issue")), title="Issue " + opt("--issue")))); save()
    print("task", n)
elif args[:2] == ["task", "approve"]:
    t = next(t for t in w["tasks"] if t["id"] == int(args[2])); t["state"] = "passed"
    t["decision"] = dict(by="user", commit=t["commit"], verdict="approved", reason=None); save()
    if w["auto_push"]: push(t)
elif args[:2] == ["task", "pr"]: push(next(t for t in w["tasks"] if t["id"] == int(args[2])))
else: fail("the fake nook does not know " + " ".join(args))
"""
)


class World(unittest.TestCase):
    """Each test gets a world of its own. `self.clone` is a clone of `acme/app`, a program in Python."""

    settings = None
    template = None

    def _make_template(self):
        """The repository and its clone, made once and then copied, because Git takes most of the time."""
        self.sh(self.top, "git", "init", "-q", "--bare", str(self.origin))
        self.sh(self.top, "git", "clone", "-q", "https://github.com/Acme/app.git", str(self.clone))
        self.write(
            self.clone,
            {
                "nook.toml": NOOK_TOML,
                "app/add.py": "def add(a, b):\n    return a + b\n",
                "app/sub.py": "x = 1\n",
                "app/deep/one.py": "one = 1\n",
                "docs/a.md": "a\n",
                "docs/b.md": "b\n",
                ".gitignore": "__pycache__/\n",
                "tests/__init__.py": "",
                "README.md": "app\n",
                "web/a.js": "a\n",
                "web/b.js": "b\n",
                "tests/test_add.py": "import unittest\nfrom app.add import add\n\n\nclass T(unittest.TestCase):\n"
                "    def test_add(self):\n        self.assertEqual(add(1, 2), 3)\n",
            },
        )
        self.commit(self.clone, "Begin")
        self.sh(self.clone, "git", "push", "-q", "origin", "main")
        World.template = Path(tempfile.mkdtemp(prefix="jig-test-"))
        atexit.register(shutil.rmtree, World.template, ignore_errors=True)
        shutil.move(self.origin, World.template / "origin.git")
        shutil.move(self.clone, World.template / "app")

    def setUp(self):
        self.top = Path(os.path.realpath(tempfile.mkdtemp(prefix="jig-test-")))
        self.addCleanup(shutil.rmtree, self.top, ignore_errors=True)
        self.home, self.origin, self.clone = self.top / "home", self.top / "origin.git", self.top / "code" / "app"
        self.file = self.top / "world.json"
        fakes = self.top / "bin"
        for d in (self.home, fakes, self.clone.parent):
            d.mkdir()
        for name, text in (("gh", GH), ("nook", NOOK)):
            (fakes / name).write_text(text.format(python=sys.executable, world=str(self.file)))
            (fakes / name).chmod(0o755)
        gone = [k for k in os.environ if k.startswith(("GIT_", "NOOK_", "JIG_"))]
        env = {
            **{k: v for k, v in os.environ.items() if k not in gone},
            "HOME": str(self.home),
            "PATH": f"{fakes}:{os.environ['PATH']}",
            "GIT_CONFIG_NOSYSTEM": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        env.pop("XDG_CONFIG_HOME", None)
        patch = unittest.mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        (self.home / ".gitconfig").write_text(
            "[user]\nname = A\nemail = a@example.com\n[init]\ndefaultBranch = main\n[commit]\ngpgsign = false\n"
            f'[url "{self.origin}"]\ninsteadOf = https://github.com/Acme/app.git\n'
        )
        self.world = {
            "calls": [],
            "issues": {},
            "authors": {},
            "pulls": [],
            "tasks": [],
            "runs": {},
            "jobs": {},
            "main_runs": [],
            "run": {},
            "logs": {},
            "old_gh": False,
            "auto_push": True,
            "origin": str(self.origin),
            "home": str(self.home),
        }
        self.save()
        self.issue(12)
        if World.template is None:
            self._make_template()
        shutil.copytree(World.template / "origin.git", self.origin)
        shutil.copytree(World.template / "app", self.clone)
        if self.settings is not None:
            (self.clone / "jig.toml").write_text(self.settings)
            self.allow()
        ship.WAIT = 0
        self.addCleanup(self.only_known_names)

    def only_known_names(self):
        """Every call of nook in every test is one that `jig/nook.py` lists."""
        for _, *call in self.calls("nook"):
            if call[0] == "run":
                call.pop()  # The text for the agent.
            words = " ".join(call[: 2 if call[0] in ("task", "project") else 1])
            self.assertIn(words, nook.COMMANDS)
            self.assertLessEqual({x for x in call if x.startswith("-")}, nook.COMMANDS[words], call)

    # The world.

    def save(self):
        self.file.write_text(json.dumps(self.world))

    @contextlib.contextmanager
    def change(self):
        """Changes what GitHub and nook say."""
        self.world = json.loads(self.file.read_text())
        yield self.world
        self.save()

    def now(self):
        return json.loads(self.file.read_text())

    def calls(self, *begin):
        return [c for c in self.now()["calls"] if c[: len(begin)] == list(begin)]

    def issue(self, number, state="OPEN", body="", milestone="One", labels=(), who="OWNER"):
        with self.change() as w:
            w["issues"][str(number)] = {
                "number": number,
                "state": state,
                "title": f"Issue {number}",
                "body": body,
                "labels": [{"name": n} for n in labels],
                "milestone": milestone and {"title": milestone},
            }
            w["authors"][str(number)] = {"user": {"login": "somebody"}, "author_association": who}

    def pull(self, branch, commit="0" * 40, files=(), who="me", **more):
        with self.change() as w:
            w["pulls"].append(
                {
                    "number": 100 + len(w["pulls"]),
                    "headRefName": branch,
                    "headRefOid": commit,
                    "state": "OPEN",
                    "baseRefName": "main",
                    "author": {"login": who},
                    "files": [{"path": f} for f in files],
                    "statusCheckRollup": [],
                    "mergeable": "MERGEABLE",
                    "reviewDecision": "",
                    "createdAt": "2030-01-01T00:00:00Z",
                    **more,
                }
            )

    def finish_task(self, number, state="needs_review", gates=("test",)):
        """Does what nook does when an agent has ended and the gates have run."""
        with self.change() as w:
            t = w["tasks"][number - 1]
            t["commit"], t["state"] = self.sh(t["worktree"], "git", "rev-parse", "HEAD"), state
            t["checks"] = [{"name": g, "outcome": "passed", "commit": t["commit"]} for g in gates]
        return Path(t["worktree"])

    # The repository.

    def sh(self, cwd, *args, ok=False, env=None):
        done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, env={**os.environ, **(env or {})})
        if done.returncode and not ok:
            raise AssertionError(f"{args} failed: {done.stdout}{done.stderr}")
        return done if ok else done.stdout.strip()

    def write(self, folder, files):
        for name, text in files.items():
            Path(folder, name).parent.mkdir(parents=True, exist_ok=True)
            Path(folder, name).write_text(text)

    def commit(self, folder, message="Change", files=None):
        self.write(folder, files or {})
        self.sh(folder, "git", "add", "-A")
        self.sh(folder, "git", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", message)
        return self.sh(folder, "git", "rev-parse", "HEAD")

    def tree(self, branch="own", files=None):
        """A worktree with a commit, made by hand."""
        folder = self.top / "trees" / branch
        self.sh(self.clone, "git", "worktree", "add", "-q", "--no-track", "-b", branch, str(folder), "origin/main")
        if files:
            self.commit(folder, files=files)
        return folder

    def move_main(self, files):
        self.commit(self.clone, "Meanwhile", files)
        self.sh(self.clone, "git", "-c", "core.hooksPath=/dev/null", "push", "-q", "origin", "main")

    # jig.

    def project(self):
        return project.find(self.clone)

    @contextlib.contextmanager
    def person(self, *said):
        """A person at a terminal. They choose by the first words of a choice, take the marked one with "", leave
        with None, and type a line where one is read. Gives what they see, and the choices of each list."""
        said, out = iter(said), io.StringIO()
        out.lists = []

        def pick(question, choices, start):
            out.lists.append(list(choices))
            word = next(said)
            out.write(f"{question}\n" + "".join(f"  {c}\n" for c in choices))
            if not word:
                return None if word is None else start
            return next(n for n, c in enumerate(choices) if c.startswith(word))

        with (
            unittest.mock.patch.object(choose, "person", lambda _: None),
            unittest.mock.patch.object(choose, "pick", pick),
            unittest.mock.patch.object(choose, "line", lambda _: next(said)),
            contextlib.redirect_stdout(out),
        ):
            yield out
        self.assertEqual(list(said), [], "the person was not asked as often as the test thought")

    def allow(self):
        with self.person("Yes"):
            project.allow(self.project())

    def findings(self, *lines, looked="the whole diff, by an agent that did not write it"):
        """A file with the findings of a review."""
        file = self.top / "findings.md"
        file.write_text("\n".join([f"looked at: {looked}", "", *lines]))
        return file

    def reviewed(self, folder, *lines, says="noted review"):
        return self.lets("review", folder, self.findings(*lines), says=says)

    def jig(self, *args, at=None):
        """Runs a command, and returns its exit code and all that it says."""
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            try:
                main(["-C", str(at or self.clone), *map(str, args)])
            except SystemExit as e:
                code = e.code
        return code, said.getvalue()

    def lets(self, *args, says="", at=None):
        code, said = self.jig(*args, at=at)
        self.assertEqual(code, 0, said)
        self.assertIn(says, said)
        return said

    def refuses(self, *args, says, at=None):
        code, said = self.jig(*args, at=at)
        self.assertEqual(code, 1, said)
        self.assertIn(says, said)
        return said
