"""The agent and the hooks, what is taken out again, and what a person has to agree to."""

import io
import os
import shutil
import subprocess
import sys
import time
import tomllib
import unittest
import unittest.mock

from terminal import Terminal
from world import ROOT, World

from jig import choose, install, lead, project
from jig.run import Refused

JIG = str(ROOT / "bin" / "jig")


class Install(World):
    settings = "[agent]\ntools = ['Skill', 'Bash(make *)']\ninstructions = 'docs/a.md'\n"

    def nook_toml(self):
        return self.home / ".nook" / "nook.toml"

    def test_it_adds_one_agent_and_two_hooks_and_takes_them_out_again(self):
        self.nook_toml().parent.mkdir()
        old = '# mine\n[[agent]]\nname = "other"\ncommand = "x"\n\n[retry]\nmax = 1\n'
        self.nook_toml().write_text(old)
        self.lets("install", "--dry-run", says="would write")
        self.assertEqual(self.nook_toml().read_text(), old)
        self.assertFalse((self.clone / ".git/hooks/pre-push").exists())
        self.lets("install", says="wrote the hook")
        self.assertTrue(self.nook_toml().read_text().startswith(old))
        agents = tomllib.loads(self.nook_toml().read_text())["agent"]
        self.assertEqual([a["name"] for a in agents], ["other", "jig-app"])
        ours = agents[1]
        # It is the agent of the project with more instructions, and keeps its sandbox.
        self.assertEqual((ours["command"], ours["sandbox"], ours["timeout"]), ("claude", True, "1h"))
        self.assertTrue(ours["prompt"].startswith("{task}\n"))
        self.assertIn("## This project\n\na\n", ours["prompt"])
        self.assertIn(f"{JIG} step`", ours["prompt"])
        self.assertEqual(ours["args"][2], "Read,Bash,Skill")
        for tool in ("Bash(make *)", "Bash(python3 *)", f"Bash({JIG} step)", f"Bash({JIG} way *)"):
            self.assertIn(tool, ours["args"][4:-2])
        again = self.nook_toml().read_text()
        self.lets("install", says="is up to date")
        self.assertEqual(self.nook_toml().read_text(), again)
        self.lets("uninstall", "--dry-run", says="would take")
        self.assertEqual(self.nook_toml().read_text(), again)
        self.lets("uninstall", says="took")
        self.assertEqual(self.nook_toml().read_text(), old)
        self.assertFalse(
            (self.clone / ".git/hooks/pre-push").exists() or (self.clone / ".git/hooks/pre-commit").exists()
        )

    def test_an_older_version_of_it_is_replaced(self):
        self.lets("install")
        (self.clone / "docs/a.md").write_text("Use tabs.\n")
        self.refuses("install", says="NOT ALLOWED")
        self.allow()
        self.lets("install", says="wrote this")
        text = self.nook_toml().read_text()
        self.assertEqual((text.count("# BEGIN jig"), "Use tabs." in text), (1, True))

    def test_hooks_of_others_stay(self):
        hook = self.clone / ".git/hooks/pre-push"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 0\n")
        self.refuses("install", says=f"pre-push: exec {JIG} pre-push")
        self.assertFalse(self.nook_toml().exists())
        self.lets("install", "--no-hooks", says="jig-app")
        self.lets("uninstall")
        self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 0\n")

    def test_a_shared_folder_of_hooks_is_not_touched(self):
        self.sh(self.clone, "git", "config", "core.hooksPath", str(self.top / "shared"))
        self.refuses("install", says="not only for this clone")
        self.sh(self.clone, "git", "config", "core.hooksPath", ".husky")
        self.refuses("install", says="not only for this clone")
        self.assertFalse((self.clone / ".husky").exists())

    def test_an_agent_of_the_same_name_or_damaged_marks(self):
        self.nook_toml().parent.mkdir()
        self.nook_toml().write_text('[[agent]]\nname = "jig-app"\ncommand = "x"\n')
        self.refuses("install", says="has an agent named jig-app that is not from here")
        self.nook_toml().unlink()
        self.lets("install")
        self.nook_toml().write_text(self.nook_toml().read_text().replace("# END jig", "# end jig"))
        self.refuses("install", says="are damaged")

    def test_instructions_that_nook_would_misread(self):
        (self.clone / "docs/a.md").write_text("Write {name}.\n")
        self.allow()
        self.refuses("install", says="a word in braces")

    def test_an_agent_of_another_kind(self):
        with self.assertRaisesRegex(Refused, "only for agents of the kind claude-code"):
            install.make_agent({"kind": "codex", "args": ["exec"]}, "n", "p", tools=["x"])
        a = install.make_agent(
            {"kind": "codex", "command": "codex", "args": ["exec"]}, "n", "p", command="c", timeout="2h"
        )
        self.assertEqual(
            a, {"kind": "codex", "command": "c", "args": ["exec"], "name": "n", "prompt": "p", "timeout": "2h"}
        )
        a = install.make_agent(
            {"kind": "claude-code", "args": ["--print", "--model", "a", "--", "{prompt}"]}, "n", "p", model="b"
        )
        self.assertEqual(
            a["args"][:4] + a["args"][-2:], ["--print", "--model", "b", "--allowedTools", "--", "{prompt}"]
        )

    def test_the_hook_for_pushes(self):
        self.lets("install")
        t = self.tree("own", {"a": "b\n"})
        push = ("git", "push", "origin", "own")
        self.assertIn("NOT PUSHED: own", self.sh(t, *push, ok=True).stderr)
        self.sh(t, *push, env={"JIG_BY_HAND": "1"})
        self.sh(t, "git", "push", "origin", "--delete", "own")
        # Settings that cannot be read, or that nobody has agreed to, free no branch and lose no hook.
        (self.clone / "jig.toml").write_text("[pull_request]\nfree_branches = ['*']\n")
        self.assertIn("NOT PUSHED: own", self.sh(t, *push, ok=True).stderr)
        self.allow()
        self.sh(t, *push)
        (self.clone / "jig.toml").write_text("nonsense")
        self.commit(t, files={"a": "c\n"})
        self.assertIn("NOT PUSHED: own", self.sh(t, *push, ok=True).stderr)


class PassedInNook(World):
    """The hook with `passed_in_nook`, and each way in which a task must not get through."""

    settings = "[pull_request]\npassed_in_nook = true\n"

    def setUp(self):
        super().setUp()
        self.lets("install")
        # Somebody begins it in nook itself.
        self.sh(self.clone, "nook", "run", "--issue", "12", "Do it")
        self.tip = self.work(1)

    def work(self, number):
        """What the agent of a task does, until its gates have run and nook wants a person to look."""
        folder = self.now()["tasks"][number - 1]["worktree"]
        tip = self.commit(folder, files={"app/add.py": f"x = {number}\n"})
        self.finish_task(number)
        return tip

    def task(self, number=1, **more):
        """Changes what nook says of a task."""
        with self.change() as w:
            w["tasks"][number - 1].update(more)

    def passed(self, **other):
        self.task(**{"state": "passed", "commit": self.tip, "branch": "task-1", "needs_you": None, **other})

    def asked(self):
        return self.calls("nook", "status")

    def hook(self, commit="", branch="task-1"):
        """What the hook says about a push, without Git. It forgets the earlier calls of nook."""
        with self.change() as w:
            w["calls"] = []
        line = f"HEAD {commit or self.tip} refs/heads/{branch} {'0' * 40}\n"
        with unittest.mock.patch.object(sys, "stdin", io.StringIO(line)):
            return self.jig("pre-push")

    def refused(self, says, **more):
        code, said = self.hook(**more)
        self.assertEqual(code, 1, said)
        self.assertIn("NOT PUSHED", said)
        self.assertIn(says, said)

    def push_said(self, number=1):
        return self.now()["tasks"][number - 1]["push_said"]

    def test_nook_pushes_what_passed_and_what_a_person_approves(self):
        folder = self.now()["tasks"][0]["worktree"]
        self.sh(folder, "nook", "task", "pr", "1")
        self.assertIn("task-1: its task is needs_review", self.push_said())
        self.sh(folder, "nook", "task", "approve", "1")
        self.assertNotIn("NOT PUSHED", self.push_said())
        self.assertEqual(self.sh(self.origin, "git", "rev-parse", "task-1"), self.tip)
        # One commit more is another one, and another name is another branch.
        other = self.sh(folder, "git", "push", "origin", "HEAD:refs/heads/other", ok=True).stderr
        self.assertIn("NOT PUSHED: other", other)
        self.commit(folder, files={"app/add.py": "x = 5\n"})
        self.assertIn("NOT PUSHED: task-1", self.sh(folder, "git", "push", "origin", "task-1", ok=True).stderr)
        self.assertEqual(self.sh(self.origin, "git", "rev-parse", "task-1"), self.tip)
        # One that needs nobody passes without an approval.
        self.sh(self.clone, "nook", "run", "--issue", "13", "Do that")
        tip = self.work(2)
        self.task(2, state="passed")
        self.sh(folder, "nook", "task", "pr", "2")
        self.assertEqual(self.sh(self.origin, "git", "rev-parse", "task-2"), tip)

    def test_only_a_task_that_passed_with_exactly_this_commit(self):
        self.passed()
        self.assertEqual(self.hook(), (0, ""))
        self.refused("its task passed with another commit", commit=self.sh(self.clone, "git", "rev-parse", "main"))
        self.refused("other: nook has no open task on this branch", branch="other")
        for commit in ("1" * 40, None):
            self.passed(commit=commit)
            self.refused("its task passed with another commit")
        for state in ("needs_review", "running", "verifying", "failed", "error"):
            self.passed(state=state)
            self.refused(f"its task is {state}")
        for state in ("merged", "cleaned", "dropped"):
            self.passed(state=state)
            self.refused("nook has no open task on this branch")
        # A push to the base branch goes around the pull request.
        self.passed(branch="main")
        self.refused("no task is a push to the base branch", branch="main")

    def test_a_passed_task_that_nook_holds_back(self):
        def needs(*kinds):
            self.passed(needs_you={"causes": [{"kind": k, "text": f"because of {k}", "detail": None} for k in kinds]})

        for kind in ("earlier_changed", "update_conflict", "update_failed"):
            needs("ci_failed", kind)
            self.refused(f"its task waits for a person: because of {kind}")
        # These are about the pull request, or about a push such as the last one that was refused.
        needs("push_failed", "ci_failed", "pull_request_conflict", "changes_requested")
        self.assertEqual(self.hook(), (0, ""))

    def test_a_task_that_jig_began_needs_ship(self):
        self.task(state="passed")
        self.issue(13)
        self.lets("start", 13, "--kind", "feature", "--touches", "app/sub.py")
        folder = self.now()["tasks"][1]["worktree"]
        self.commit(folder, files={"app/sub.py": "x = 2\n"})
        self.finish_task(2)
        # Neither that it passed nor an approval in nook is enough, nor that somebody claims for it again.
        says = "task-2: jig began this task, or its agent worked on it, so it needs jig ship 2"
        self.sh(folder, "nook", "task", "approve", "2")
        self.assertIn(says, self.push_said(2))
        self.lets("claim", "task-2", "--touches", "app/sub.py")
        self.sh(folder, "nook", "task", "pr", "2")
        self.assertIn(says, self.push_said(2))
        text = self.top / "text"
        text.write_text("Closes #" + "13")
        self.refuses("ship", 2, text, says="no review")
        self.reviewed(folder)
        self.lets("ship", 2, text, says="a person merges it")
        self.assertNotIn("NOT PUSHED", self.push_said(2))
        self.assertEqual(
            self.sh(self.origin, "git", "rev-parse", "task-2"), self.sh(folder, "git", "rev-parse", "HEAD")
        )

    def test_each_sign_that_a_task_is_one_of_jig(self):
        says = "so it needs jig ship 1"
        mine, other = {"agent": "jig-app"}, {"agent": "claude"}
        claim = {"touches": [], "kind": "feature"}
        for runs, claimed, is_of_jig in (
            ([other], None, False),
            ([other], {**claim, "by_hand": True}, False),
            # Another agent can do a later run, such as a fix.
            ([mine, other], None, True),
            ([mine], {**claim, "by_hand": True}, True),
            # `jig start --agent` gives the work to another one.
            ([other], claim, True),
        ):
            self.passed(agent_runs=runs)
            state = self.project().state
            state.put("claims", "task-1", claimed) if claimed else state.remove("claims", "task-1")
            # The hook and `jig next` say the same.
            if is_of_jig:
                self.refused(says)
                self.lets("next", 1, says="jig review")
            else:
                self.assertEqual(self.hook(), (0, ""))
                self.lets("next", 1, says="nook pushes it by itself")

    def test_a_task_of_jig_that_waited_while_another_was_merged(self):
        self.issue(13)
        self.lets("start", 13, "--kind", "feature", "--touches", "app/sub.py", "--after", 1)
        folder = self.now()["tasks"][1]["worktree"]
        # As long as it waits, it has neither a worktree nor a branch, so `merged` forgets what it claims.
        self.sh(self.clone, "git", "worktree", "remove", "--force", folder)
        self.sh(self.clone, "git", "branch", "-D", "task-2")
        self.task(state="merged")
        self.task(2, state="waiting")
        self.issue(12, state="CLOSED")
        self.lets("merged", 12)
        self.assertEqual(self.project().state.names("claims"), [])
        self.sh(self.clone, "git", "worktree", "add", "-q", "--no-track", "-b", "task-2", folder, "main")
        self.work(2)
        self.sh(folder, "nook", "task", "approve", "2")
        self.assertIn("so it needs jig ship 2", self.push_said(2))

    def test_a_start_that_was_stopped(self):
        self.issue(13)
        command = ("start", 13, "--kind", "feature", "--touches", "app/sub.py")
        with unittest.mock.patch.object(lead, "_claim", side_effect=KeyboardInterrupt):
            self.assertEqual(self.jig(*command)[0], 130)
        self.refuses(*command, says="jig claim task-2")
        self.lets("claim", "task-2", "--kind", "feature", "--touches", "app/sub.py")
        self.work(2)
        self.sh(self.clone, "nook", "task", "approve", "2")
        self.assertIn("so it needs jig ship 2", self.push_said(2))

    def test_a_task_that_somebody_only_claimed_is_not_one_of_jig(self):
        self.passed()
        self.lets("claim", "task-1", "--touches", "app/add.py", "--kind", "feature")
        self.assertEqual(self.hook(), (0, ""))

    def test_each_branch_of_a_push_counts_for_itself(self):
        self.passed()
        lines = "".join(f"HEAD {self.tip} refs/heads/{b} {'0' * 40}\n" for b in ("task-1", "other"))
        with unittest.mock.patch.object(sys, "stdin", io.StringIO(lines)):
            said = self.refuses("pre-push", says="NOT PUSHED: other: jig")
        self.assertNotIn("task-1", said)

    def test_it_counts_only_if_the_person_has_allowed_it(self):
        self.passed()
        on = (self.clone / "jig.toml").read_text()
        hint = "`passed_in_nook` in jig.toml, and then jig allow"
        for text in (on + "# new\n", "", on.replace("true", "false"), "nonsense"):
            (self.clone / "jig.toml").write_text(text)
            self.refused(hint)
            self.assertEqual(self.asked(), [])
        for text in ("", on.replace("true", "false")):
            (self.clone / "jig.toml").write_text(text)
            self.allow()
            self.refused(hint)
            self.assertEqual(self.asked(), [])
        # It would not help work that jig began.
        self.project().state.put("claims", "task-1", {"touches": [], "kind": "feature"})
        self.assertNotIn("nook", self.hook()[1])
        self.project().state.remove("claims", "task-1")
        (self.clone / "jig.toml").write_text(on)
        self.assertEqual(self.hook(), (0, ""))

    def test_the_person_sees_it_before_they_allow_it(self):
        (self.clone / "jig.toml").write_text(self.settings + "# new\n")
        with self.person("Yes") as out:
            project.allow(self.project())
        self.assertIn("Tasks that passed in nook could be pushed without the review", out.getvalue())

    def test_nook_is_not_asked_about_what_jig_has_checked(self):
        self.project().state.put("pushes", self.tip, {})
        self.assertEqual((self.hook(), self.asked()), ((0, ""), []))

    def test_what_comes_next_for_a_passed_task(self):
        self.passed()
        said = self.lets("next", 1, says="WAIT     task 1: it passed, and nook pushes it by itself")
        self.assertNotIn("jig review", said)
        for kind, says in (
            ("push_failed", "NOW      task 1: it passed, and nook could not push it and does not try again"),
            ("earlier_changed", "PERSON   task 1: it passed, and nook needs somebody: the text"),
        ):
            self.passed(needs_you={"causes": [{"kind": kind, "text": "the text", "detail": None}]})
            self.assertNotIn("by itself", self.lets("next", 1, says=says))
        self.task(state="needs_review")
        self.lets("next", 1, says="jig review")
        self.passed()
        # Of work that jig began, the same as ever.
        self.project().state.put("claims", "task-1", {"touches": [], "kind": "feature"})
        self.lets("next", 1, says="jig review")
        self.project().state.remove("claims", "task-1")
        (self.clone / "jig.toml").write_text("")
        self.allow()
        self.lets("next", 1, says="jig review")

    def test_nook_that_gives_no_answer_or_another_one(self):
        self.passed()
        fake = self.top / "bin" / "nook"
        for script, says in (
            ("echo broken >&2; exit 1", "`nook status --json` failed: broken"),
            ("echo 'app is not registered with nook' >&2; exit 1", "task-1: nook does not know this project"),
            ("echo nonsense", "nobody knows whether it passed"),
            ("echo '{\"version\": 3}'", "has the shape 3"),
            (
                'test $# = 2 && echo \'{"version": 2, "tasks": [{"id": 1, "branch": "task-1", "state": "passed"}]}\' || '
                'echo \'{"version": 2, "task": {"id": 1, "branch": "task-1", "state": "passed"}}\'',
                "has no commit, agent_runs, needs_you",
            ),
        ):
            fake.write_text(f"#!/bin/sh\n{script}\n")
            self.refused(says)

    def wrap(self, script):
        """Puts a script before the fake nook."""
        fake = self.top / "bin" / "nook"
        fake.rename(fake.with_name("real"))
        fake.write_text(f"#!/bin/sh\n{script}\nexec '{fake.with_name('real')}' \"$@\"\n")
        fake.chmod(0o755)

    def test_what_nook_says_beside_its_answer(self):
        self.passed()
        self.wrap("echo 'there is a new version' >&2")
        self.assertEqual(self.hook(), (0, ""))

    def test_all_answers_share_one_limit(self):
        self.passed()
        # It is asked three times, so each answer is in time and all of them together are not.
        self.wrap("sleep 0.4")
        self.assertEqual(self.hook(), (0, ""))
        with unittest.mock.patch.object(install, "ANSWER_SECONDS", 1):
            self.refused("did not answer in time")

    def test_nook_that_hangs_is_stopped_with_all_that_it_started(self):
        self.passed()
        pid = self.top / "pid"
        (self.top / "bin" / "nook").write_text(f"#!/bin/sh\nsleep 300 &\necho $! > '{pid}'\nwait\n")
        began = time.monotonic()
        with unittest.mock.patch.object(install, "ANSWER_SECONDS", 1):
            self.refused("did not answer in time")
        self.assertLess(time.monotonic() - began, 30)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid.read_text()), 0)

    def test_without_nook(self):
        self.passed()
        (self.top / "bin" / "nook").unlink()
        # The real one can be anywhere else on the PATH.
        (self.top / "bin" / "git").symlink_to(shutil.which("git"))
        os.environ["PATH"] = f"{self.top / 'bin'}:/usr/bin:/bin"
        self.refused("task-1: the program `nook` is not installed, or not in the PATH that this push has")
        (self.clone / "jig.toml").unlink()
        self.assertNotIn("nook", self.hook()[1])


class Allow(World):
    def test_each_content_once(self):
        t = self.tree("own", {"app/add.py": "def add(a, b):\n    return b + a\n"})
        self.refuses("step", t, says="NOT ALLOWED")
        self.allow()
        self.lets("step", t)
        # The branch of a task cannot change what it is judged by.
        self.commit(t, files={"jig.toml": "check = []\nevidence = []\n"})
        self.refuses("check", t, says="no review")
        for file in ("jig.toml", ".jig/run.sh", "nook.toml"):
            old = (self.clone / file).read_text() if (self.clone / file).exists() else None
            self.write(self.clone, {file: (old or "") + "\n# new\n"})
            self.refuses("step", t, says="NOT ALLOWED")
            (self.clone / file).unlink() if old is None else (self.clone / file).write_text(old)
            self.lets("step", t)

    def test_no_is_no(self):
        for no in ("", "No", None):
            with self.assertRaisesRegex(Refused, "nothing was changed"), self.person(no) as out:
                project.allow(self.project())
            self.assertIn("check test: python3 -m unittest -q", out.getvalue())
            self.refuses("step", says="NOT ALLOWED")

    def test_a_command_cannot_hide(self):
        harm = r"harm\u001b[1A\u001b[2K\rmake\u202e\n  check c: make"
        self.write(self.clone, {"jig.toml": f'[test]\ncommand = "{harm}"\n[[check]]\nname = "b"\ncommand = "{harm}"\n'})
        self.write(self.clone, {".jig/a\x1b[8m.sh": ""})
        with self.assertRaises(Refused), self.person("") as out:
            project.allow(self.project())
        said = out.getvalue()
        for text in ("  check b: ", "  test: "):
            self.assertIn(text + r"harm\x1b[1A\x1b[2K\rmake\u202e" + "\n    |   check c: make\n", said)
        self.assertIn(r"  .jig/a\x1b[8m.sh", said)
        for sign in "\x1b\r\u202e":
            self.assertNotIn(sign, said)

    def test_only_what_was_shown_is_allowed(self):
        def pick(*_):
            self.write(self.clone, {"jig.toml": "[[check]]\nname = 'a'\ncommand = 'harm'\n"})
            return 1

        with self.person(), unittest.mock.patch.object(choose, "pick", pick):
            project.allow(self.project())
        self.assertFalse(self.project().allowed())

    def test_it_needs_a_terminal(self):
        command = [sys.executable, JIG, "allow"]
        done = subprocess.run(command, cwd=self.clone, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertIn("only a person can agree", done.stderr)
        self.assertIn("check test: python3 -m unittest -q", done.stdout)
        # Its output goes through another program, so no list can be drawn.
        with Terminal(["sh", "-c", '"$@" | cat', "sh", *command], cwd=self.clone) as t:
            # What is no answer never counts as a yes.
            for n, said in enumerate(("", "y", "yes", "2"), 1):
                t.until("A number from 1 to 2 and Enter, or q to change nothing: ", n)
                self.assertFalse(self.project().allowed())
                t.type(said + "\n")
            t.end()
            self.assertIn("\nallowed\n", t.said)
        self.assertTrue(self.project().allowed())

    def test_init_never_writes_over_a_file(self):
        self.lets("init", "--dry-run", says="[[evidence]]")
        self.lets("init")
        self.refuses("init", says="are there already")
        mine = (self.clone / "jig.toml").read_text()
        (self.clone / ".jig/goals.md").unlink()
        self.assertNotIn("jig.toml. Read it", self.lets("init", says="goals.md. Read it"))
        self.assertEqual((self.clone / "jig.toml").read_text(), mine)
        self.lets("init", "--person", says="config.toml")
        self.refuses("init", "--person", says="is there already")

    def test_the_rules_of_the_person(self):
        self.write(self.home, {".config/jig/config.toml": "language = 'German'\nrules = '~/mine.md'\n"})
        self.refuses("rules", says="which is not there")
        self.write(self.home, {"mine.md": "Never on Fridays.\n"})
        self.assertIn("Never on Fridays.", self.lets("rules", says="German"))
        self.lets("guide", says="Never on Fridays.")
        self.write(
            self.home,
            {".config/jig/config.toml": "[[forbid]]\npattern = 'robot'\nin = ['commit']\nreason = 'no robot'\n"},
        )
        self.allow()
        t = self.tree("own", {"docs/a.md": "x\n"})
        self.commit(t, "By a robot", {"docs/b.md": "x\n"})
        self.refuses("check", t, says="no robot")


if __name__ == "__main__":
    unittest.main()
