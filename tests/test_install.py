"""The agent and the hooks, what is taken out again, and what a person has to agree to."""

import os
import pty
import subprocess
import sys
import tomllib
import unittest
import unittest.mock

from world import ROOT, World

from jig import choose, install, project
from jig.run import Refused


def read_until(stream, end):
    """What a program says until it asks."""
    said = ""
    while not said.endswith(end):
        c = stream.read(1)
        assert c, said
        said += c
    return said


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
        ours, theirs = pty.openpty()
        child = subprocess.Popen(command, cwd=self.clone, stdin=theirs, stdout=subprocess.PIPE, text=True)
        # What is no answer never counts as a yes.
        for said in (b"\n", b"y\n", b"yes\n", b"2\n"):
            self.assertIn("A number from 1 to 2", read_until(child.stdout, "nothing: "))
            os.write(ours, said)
        self.assertIn("allowed", child.communicate(timeout=30)[0])
        os.close(ours)
        os.close(theirs)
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
