"""Each refusal of a command, with a case that is refused and one that is let through."""

import os

from world import World

from jig import watch

REVIEW = "read the whole diff, nothing left"
PLAIN = "check = []\n"


class Evidence(World):
    settings = (
        PLAIN
        + """
[[evidence]]
name = "review"
belongs_to = "patch"
[[evidence]]
name = "words"
belongs_to = "patch"
only = ["app/add.py"]
[[evidence]]
name = "suite"
belongs_to = "commit"
command = "test -n \\"$JIG_COMMIT\\" && test ! -e fail && echo all pass"
[[evidence]]
name = "docs"
belongs_to = "patch"
only = ["docs/**"]
command = "sh -c 'echo $#' x"
timeout = "1s"
"""
    )

    def setUp(self):
        super().setUp()
        self.tree_ = self.tree("own", {"app/add.py": "x = 1\n"})

    def test_a_note(self):
        t = self.tree_
        self.refuses("note", "words", t, "fine", says="say what was looked at")
        self.refuses("note", "review", t, REVIEW, says="jig review DIR FILE")
        self.refuses("note", "reviews", t, REVIEW, says="no evidence named reviews. It has: review, words, suite, docs")
        self.refuses("note", "suite", t, "I ran all of it", says="only its result counts")
        self.write(t, {"new": ""})
        self.refuses("note", "words", t, REVIEW, says="something is not committed")
        (t / "new").unlink()
        self.refuses("check", t, says="no words: jig note words DIR TEXT")
        self.lets("note", "words", t, REVIEW, says="noted words")

    def test_a_command(self):
        t = self.tree_
        self.refuses("evidence", "review", t, says="has no command")
        self.lets("evidence", "suite", t, "--dry-run", says="would run")
        self.refuses("check", t, says="no suite: jig evidence suite DIR")
        self.commit(t, files={"fail": ""})
        self.refuses("evidence", "suite", t, says="NOT NOTED: suite: it ended with 1")
        self.sh(t, "git", "rm", "-q", "fail")
        self.refuses("evidence", "suite", t, says="something is not committed")
        self.commit(t)
        self.lets("evidence", "suite", t, says=": all pass")
        self.lets("evidence", "docs", t, "--", "--a", "b c", says=": 2")
        self.move_main({"web/a.js": "z\n"})
        self.refuses("evidence", "suite", t, says="main is not merged in")

    def test_a_command_that_changes_files_or_does_not_end(self):
        for command, says in (("touch new", "changed while suite ran"), ("sleep 60", "did not end in 1 seconds")):
            (self.clone / "jig.toml").write_text(
                f"check = []\n[[evidence]]\nname = 'suite'\nbelongs_to = 'commit'\ntimeout = '1s'\ncommand = '{command}'\n"
            )
            self.allow()
            self.refuses("evidence", "suite", self.tree_, says=says)
            (self.tree_ / "new").unlink(missing_ok=True)

    def test_how_long_a_record_holds(self):
        t = self.tree_
        self.reviewed(t)
        self.lets("note", "words", t, REVIEW)
        self.lets("evidence", "suite", t)
        self.lets("check", t, says="ready")
        self.move_main({"web/a.js": "z\n"})
        self.refuses("check", t, says="main is not merged in")
        self.sh(t, "git", "merge", "-q", "-m", "m", "origin/main")
        said = self.refuses("check", t, says="no suite")
        self.assertIn("(the same change at", said)
        self.assertNotIn("no review", said)
        self.lets("evidence", "suite", t)
        self.lets("check", t)
        self.commit(t, files={"app/add.py": "x  = 1\n"})
        self.assertIn("no review", self.refuses("check", t, says="no suite"))

    def test_evidence_for_some_files_only(self):
        self.assertNotIn("no docs", self.refuses("check", self.tree_, says="no suite"))
        self.commit(self.tree_, files={"docs/a.md": "new\n"})
        self.refuses("check", self.tree_, says="no docs")


class Gates(World):
    def test_what_nook_has_checked_does_not_run_again(self):
        self.allow()
        self.lets("install")
        self.lets("start", 12, "--kind", "feature", "--touches", "tests/test_add.py")
        folder = self.now()["tasks"][0]["worktree"]
        self.commit(folder, files={"tests/test_add.py": "raise SystemError\n"})
        self.reviewed(folder)
        self.finish_task(1, gates=())
        self.refuses("check", folder, says="test fails")
        self.finish_task(1, gates=("test",))
        self.lets("check", folder)
        # A result for another commit says nothing about this one.
        self.commit(folder, files={"tests/test_add.py": "raise ValueError\n"})
        self.reviewed(folder)
        self.refuses("check", folder, says="test fails")


class Others(World):
    settings = PLAIN

    def test_a_goal(self):
        self.lets("goal", says="goal: none")
        self.issue(1)
        self.refuses("goal", 1, says="has no list of issues")
        self.issue(1, state="CLOSED", body="- [ ] #" + "12")
        self.refuses("goal", 1, says="is closed")
        self.issue(1, body="- [ ] #" + "12")
        self.lets("goal", 1, says="left: #" + "12")
        self.lets("goal", "One", says="milestone One")
        self.refuses("goal", "Two", says="no open issue has the milestone Two")
        self.lets("goal", "--none", says="goal: none")
        (self.clone / "jig.toml").write_text(PLAIN + "[work]\ngoal_label = 'tracking'")
        self.refuses("goal", 1, says="no label `tracking`")
        self.issue(1, body="", labels=["tracking"])
        self.lets("goal", 1)

    def test_inside_a_task(self):
        os.environ["NOOK_TASK_ID"] = "1"
        for command in (
            ["check", "."],
            ["goal"],
            ["allow"],
            ["guide"],
            ["test"],
            ["note", "review", ".", REVIEW],
            ["install"],
        ):
            self.refuses(*command, says="this is a task of nook")
        self.lets("ways", says="flaky-test")
        self.lets("way", "bug-fix", says="# Bug fix")
        self.lets("step", self.tree("own", {"a": "b\n"}))

    def test_a_way_that_is_not_there(self):
        self.refuses("way", "magic", says="There are: bug-fix")

    def test_no_repository_and_no_github(self):
        self.refuses("goal", says="is not in a Git repository", at=self.top)
        self.sh(self.clone, "git", "remote", "remove", "origin")
        self.refuses("hot", says="is not one on GitHub")

    def test_looking_at_everything(self):
        self.pull(
            "a",
            files=["app/add.py"],
            statusCheckRollup=[{"name": "unit", "status": "COMPLETED", "conclusion": "FAILURE"}],
        )
        self.pull("b", files=["app/add.py"])
        self.pull("c", files=["app/add.py"], state="MERGED")
        with self.change() as w:
            w["main_runs"] = [{"databaseId": 9, "conclusion": "failure", "name": "CI"}]
            w["tasks"] = [{"id": 1, "branch": "t", "state": "failed"}]
            w["runs"] = {
                "c": [
                    {"head_sha": "x", "conclusion": "failure", "id": 5},
                    {"head_sha": "y", "conclusion": "success", "id": 6},
                ]
            }
            w["jobs"] = {"5": [{"name": "unit", "conclusion": "failure"}]}
        said = self.lets("watch", "--once", says="OVERLAP: #" + "100 and #" + "101 change app/add.py")
        for line in (
            "PR 100 failing: unit",
            "CI of main failed: CI, run 9",
            "task 1 failed",
            "task 1 began without jig",
        ):
            self.assertIn(line, said)
        self.lets("hot", says="100%  app/add.py")
        self.lets("rework", says="#" + "102: 2  unit 1, passed 1")
        self.assertIsInstance(watch.look(self.project()), set)
