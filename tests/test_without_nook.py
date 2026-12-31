"""The whole way of an issue without nook, and nook that is there and does not answer."""

import os
import shutil
import unittest
from pathlib import Path

from world import World

PLAN = '[[issue]]\nnumber = 12\nkind = "feature"\ntouches = ["app/add.py", "tests"]\n[[issue]]\nnumber = 13\nkind = "feature"\ntouches = ["app/add.py"]\nafter = [12]\n'


class Without(World):
    settings = (
        '[work]\nmin_free_gb = 0\n[[check]]\nname = "tests"\ncommand = "python3 -m unittest -q"\n'
        '[[evidence]]\nname = "review"\nbelongs_to = "patch"\n[[evidence]]\nname = "slow"\nbelongs_to = "commit"\ncommand = "echo fine"\n'
    )

    def setUp(self):
        super().setUp()
        (self.clone / "nook.toml").unlink()
        self.commit(self.clone, "No nook here")
        self.sh(self.clone, "git", "push", "-q", "origin", "main")
        self.allow()
        fakes = self.top / "bin"
        (fakes / "nook").unlink()
        # Only what is needed, because the real one can be anywhere else on the PATH.
        for name in ("git", "python3"):
            (fakes / name).symlink_to(shutil.which(name))
        os.environ["PATH"] = f"{fakes}:/usr/bin:/bin"
        self.assertIsNone(shutil.which("nook"))
        self.issue(1, body="- [ ] #" + "12\n- [ ] #" + "13\n")
        self.issue(13)

    def said(self, command, *args, **more):
        """What a command says. None of them may name a command of nook here."""
        text = self.lets(command, *args, **more)
        self.assertNotIn("nook ", text)
        self.assertNotIn("nook.toml", text)
        return text

    def test_an_issue_from_the_plan_to_the_end(self):
        self.said("install", says="only the Git hooks")
        self.assertFalse((self.home / ".nook").exists())
        self.said("goal", 1, says="agents: 0 at work, at most 3")
        plan = self.top / "plan.toml"
        plan.write_text(PLAN)
        self.said("plan", plan, says="wave 2")
        said = self.said("next", says="jig work issue-12 --issue 12 --kind feature --touches app/add.py tests")
        self.assertNotIn("issue-13", said)
        self.refuses("start", 12, "--kind", "feature", "--touches", "app/add.py", says="Without it: jig work issue-12")
        self.refuses(
            "work",
            "b",
            "--issue",
            13,
            "--kind",
            "feature",
            "--touches",
            "app/add.py",
            says="the plan puts it behind #" + "12",
        )
        self.said(
            "work",
            "issue-12",
            "--issue",
            12,
            "--kind",
            "feature",
            "--touches",
            "app/add.py",
            "tests",
            says="Start an agent",
        )
        self.refuses(
            "work",
            "again",
            "--issue",
            12,
            "--kind",
            "feature",
            "--touches",
            "docs/a.md",
            says="issue-12 works on #" + "12 already",
        )
        kickoff = next(self.project().state.folder.glob("kickoffs/*")).read_text()
        self.assertIn("The issue #" + "12: Issue 12", kickoff)

        # The agent works, and the lead commits.
        folder = self.top / "code" / "app.worktrees" / "issue-12"
        self.assertNotIn("start 13", self.said("next", says="nothing is changed in it yet"))
        self.write(folder, {"app/add.py": "def add(a, b):\n    return b + a\n"})
        self.said("step", folder)
        self.said("watch", "--once")
        self.said("conflicts", says="no conflict")
        self.said("next", "issue-12", says="something is not committed")
        self.sh(folder, "git", "commit", "-qam", "Add the other way round")
        said = self.said("next", "issue-12", says=f"jig review {folder} FILE, round 1 of 2")
        self.assertIn("jig evidence slow", said)
        self.refuses("check", folder, says="no review")
        self.reviewed(folder)
        self.said("evidence", "slow", folder)
        self.said("next", "issue-12", says=f'jig open {folder} issue-12 "TITLE" FILE')
        text = self.top / "text.md"
        text.write_text("It adds.")
        self.refuses("ship", 1, text, says="Without it: jig open DIR BRANCH TITLE FILE")
        self.refuses(
            "open", folder, "issue-12", "Add", text, says="the text does not name #" + "12, the issue of this work"
        )
        text.write_text("Closes #" + "12")
        self.said("open", folder, "issue-12", "Add", text, says="a person merges it")

        # CI fails, is read, and a correction follows.
        self.ci("FAILURE")
        self.said("next", "issue-12", says="jig rerun 5")
        self.refuses("rerun", 5, says="it broke")
        self.said("next", "issue-12", says="jig way failed-ci")
        test = (folder / "tests/test_add.py").read_text().replace("add(1, 2), 3", "add(2, 2), 4")
        self.commit(folder, files={"tests/test_add.py": test})
        self.reviewed(folder)
        self.said("evidence", "slow", folder)
        self.said("next", "issue-12", says="jig push")
        self.said("push", folder, "issue-12", "a test was wrong", says="pushed")
        with self.change() as w:  # As GitHub sees it now.
            w["pulls"][0]["headRefOid"] = self.sh(folder, "git", "rev-parse", "HEAD")
        self.ci("SUCCESS")
        self.said("next", "issue-12", says="can be merged")

        # Somebody merges it on GitHub, all commits in one. What is not merged is never removed.
        with self.change() as w:
            w["pulls"][0]["state"] = "MERGED"
        self.issue(12, state="CLOSED")
        other = self.top / "other"
        self.sh(self.top, "git", "clone", "-q", str(self.origin), str(other))
        self.commit(other, "Add", {"app/add.py": (folder / "app/add.py").read_text(), "tests/test_add.py": test})
        self.sh(other, "git", "push", "-q", "origin", "main")
        self.said("next", says="jig merged issue-12")
        self.write(folder, {"app/add.py": "late = 1\n"})
        self.said("merged", 12, says="stays: something in it is not committed")
        self.commit(folder, "Late")
        self.said("merged", 12, says="stays: no merged pull request has its last commit")
        self.sh(folder, "git", "reset", "-q", "--hard", "HEAD~1")
        self.said("merged", "issue-12", "--dry-run", says="would remove")
        self.said("merged", "issue-12", says="left: #" + "13")
        self.assertFalse(folder.exists())
        self.assertEqual(self.project().state.names("claims"), [])
        self.assertIn("- [x] #" + "12", self.now()["issues"]["1"]["body"])
        self.said("next", says="jig work issue-13 --issue 13")
        for command in (["hot"], ["rework"], ["stop"], ["stop", "--off"], ["queue", "--list"], ["uninstall"]):
            self.said(*command)
        self.assertEqual(self.calls("nook"), [])

    def ci(self, conclusion):
        with self.change() as w:
            head = w["pulls"][0]["headRefOid"]
            w["pulls"][0]["statusCheckRollup"] = [
                {
                    "name": "a",
                    "status": "COMPLETED",
                    "conclusion": conclusion,
                    "detailsUrl": "https://x/actions/runs/5/job/6",
                }
            ]
            w["run"]["5"] = {
                "id": 5,
                "run_attempt": 1,
                "status": "completed",
                "conclusion": "failure",
                "event": "pull_request",
                "head_sha": head,
            }
            w["jobs"]["5"] = [{"id": 6, "name": "a", "conclusion": "failure"}]
            w["logs"]["6"] = "it broke"

    def test_without_a_remote_it_says_what_it_needs(self):
        self.sh(self.clone, "git", "remote", "remove", "origin")
        self.allow()
        for command in (
            ["next"],
            ["plan"],
            ["claim", "a", "--touches", "app"],
            ["check", "."],
            ["watch", "--once"],
            ["conflicts"],
            ["merged", "12"],
        ):
            self.assertEqual(len(self.refuses(*command, says="is not one on GitHub").splitlines()), 1)
        for command in (["goal"], ["install"], ["stop", "--off"], ["queue", "--list"], ["ways"], ["uninstall"]):
            self.lets(*command)


class Unregistered(World):
    settings = "check = []\n[work]\nmin_free_gb = 0\n"
    WORK = ("start", 12, "--kind", "feature", "--touches", "app/add.py")

    def nook_says(self, text):
        (self.top / "bin" / "nook").write_text(f"#!/bin/sh\necho '{text}' >&2\nexit 1\n")

    def test_a_project_that_nook_does_not_know(self):
        self.nook_says("error: the repository /x is not registered with nook; run `nook init` in it")
        self.refuses(*self.WORK, says="nook does not know this project. Without it: jig work issue-12 --issue 12")
        self.lets("install", says="only the Git hooks, and no agent for nook")
        self.lets("next", says="nothing is open")

    def test_nook_that_fails_is_not_no_nook(self):
        self.nook_says("the daemon does not answer")
        plan = self.top / "plan.toml"
        plan.write_text(PLAN)
        brief = Path(self.top / "brief")
        brief.write_text("x")
        for command in (
            self.WORK,
            ("next",),
            ("work", "b", "--kind", "feature", "--touches", "app/add.py", "--brief", brief),
            ("watch", "--once"),
            ("conflicts",),
        ):
            self.refuses(*command, says="the daemon does not answer")
        self.assertEqual(self.project().state.names("claims"), [])


if __name__ == "__main__":
    unittest.main()
