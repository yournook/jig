"""The whole way of a project in Python, from `init` to `merged`, and the other way without a task."""

from pathlib import Path

from world import World


class TheWholeWay(World):
    def test_a_task(self):
        self.issue(1, body="- [ ] #" + "12 one\n- [ ] #" + "13 two\n")
        self.lets("init", says="wrote")
        self.refuses("start", 12, "--kind", "feature", "--touches", "app/add.py", says="NOT ALLOWED")
        self.allow()
        self.lets("install", says="wrote the hook")
        self.lets("goal", 1, says="left: #" + "12 #" + "13")
        self.lets("start", 12, "--kind", "feature", "--touches", "app/add.py", "tests", says="task 1")
        run = self.calls("nook", "run")[0]
        self.assertEqual(run[run.index("--agent") + 1], "jig-app")
        self.assertEqual([run[i + 1] for i, x in enumerate(run) if x == "--scope"], ["app/add.py", "tests"])
        self.assertIn("# Feature", run[-1])

        folder = self.now()["tasks"][0]["worktree"]
        self.write(folder, {"app/add.py": "def add(a, b):\n    return a - b\n"})
        self.refuses("step", folder, says="NOT FINISHED: test fails")
        self.write(folder, {"app/add.py": "def add(a, b, c=0):\n    return a + b + c\n"})
        self.lets("step", folder, says="left to the gates of nook: changed")
        self.commit(folder)
        self.finish_task(1)

        text = self.top / "text.md"
        text.write_text("Adds a third number. Closes #" + "12")
        self.refuses("ship", 1, text, says="NOT READY: no review")
        self.assertEqual(self.calls("nook", "task", "approve"), [])
        self.reviewed(folder)
        self.lets("check", folder, says="ready")
        self.lets("ship", 1, text, "--dry-run", says="would approve task 1")
        self.lets("ship", 1, text, says="a person merges it")
        self.assertEqual(len(self.now()["pulls"]), 1)
        self.assertIn("One", self.calls("gh", "pr", "edit")[0])
        self.assertEqual(self.calls("gh", "pr", "merge"), [])

        self.refuses("merged", 12, says="still open")
        self.issue(12, state="CLOSED")
        self.lets("merged", 12, "--dry-run", says="would tick")
        self.lets("merged", 12, says="left: #" + "13")
        self.assertIn("- [x] #" + "12", self.now()["issues"]["1"]["body"])

    def test_a_task_that_passed_and_a_project_that_does_not_push_by_itself(self):
        self.allow()
        self.lets("install")
        self.lets("start", 12, "--kind", "refactoring", "--touches", "app/sub.py")
        folder = self.now()["tasks"][0]["worktree"]
        self.commit(folder, files={"app/sub.py": "x = 2\n"})
        self.finish_task(1, "passed")
        with self.change() as w:
            w["auto_push"] = False
        # The hook stops nook itself as long as the evidence is missing.
        self.sh(folder, "nook", "task", "pr", "1")
        self.assertIn("NOT PUSHED", self.now()["tasks"][0]["push_said"])
        self.assertEqual(self.now()["pulls"], [])
        self.reviewed(folder)
        text = self.top / "text.md"
        text.write_text("Closes #" + "12")
        self.lets("ship", 1, text, says="a person merges it")
        self.assertEqual(len(self.now()["pulls"]), 1)

    def test_a_worktree_of_the_lead(self):
        self.allow()
        self.lets("install")
        brief = self.top / "brief.md"
        brief.write_text("Make x two.")
        said = self.lets(
            "work", "part/x", "--kind", "feature", "--touches", "app/sub.py", "--brief", brief, says="Start an agent"
        )
        folder = self.top / "code" / "app.worktrees" / "part/x"
        kickoff = Path(said.split("Read ")[1].split(" in full")[0]).read_text()
        for text in ("Make x two.", "- app/sub.py", str(folder), "# Principles", "# Feature", "jig step"):
            self.assertIn(text, kickoff)
        self.write(folder, {"app/sub.py": "x = 2\n"})
        self.sh(folder, "git", "commit", "-qam", "Make x two")
        self.assertIn("NOT PUSHED", self.sh(folder, "git", "push", "origin", "part/x", ok=True).stderr)
        text = self.top / "text.md"
        text.write_text("Makes x two.")
        self.refuses("open", folder, "part/x", "Two", text, says="no review")
        self.reviewed(folder)
        self.lets("open", folder, "part/x", "Two", text, "--dry-run", says="would push")
        self.assertEqual(self.now()["pulls"], [])
        self.lets("open", folder, "part/x", "Two", text, says="a person merges it")
        self.refuses("open", folder, "part/x", "Two", text, says="has an open pull request already")

        self.commit(folder, files={"app/sub.py": "x = 3\n"})
        self.reviewed(folder)
        self.refuses("push", folder, "part/x", "a wrong number", says="CI has not failed")
        with self.change() as w:
            w["pulls"][0]["statusCheckRollup"] = [
                {"name": "a", "status": "COMPLETED", "conclusion": "FAILURE"},
                {"name": "b", "status": "IN_PROGRESS"},
            ]
        self.refuses("push", folder, "part/x", "a wrong number", says="CI still runs (b)")
        with self.change() as w:
            w["pulls"][0]["statusCheckRollup"].pop()
        self.refuses("push", folder, "part/x", "why", says="say why in a few words")
        self.lets("push", folder, "part/x", "a wrong number", says="pushed")
        self.assertEqual(
            self.sh(self.origin, "git", "rev-parse", "part/x"), self.sh(folder, "git", "rev-parse", "HEAD")
        )
        with self.change() as w:
            w["pulls"][0]["state"] = "MERGED"
        self.lets("rework", says="pushed again: a wrong number")
