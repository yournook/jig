"""`jig rerun` and `jig conflicts`."""

import unittest
import unittest.mock

from world import World

from jig import conflicts, rerun

ESC = "\x1b"


class Rerun(World):
    settings = '[ci]\nignore = ["*mac*"]\n'

    def ci(self, attempt=1, status="completed", conclusion="failure", event="pull_request", checks=(), sha="a" * 40):
        with self.change() as w:
            w["run"] = {
                "7": {
                    "id": 7,
                    "run_attempt": attempt,
                    "status": status,
                    "conclusion": conclusion,
                    "event": event,
                    "head_sha": sha,
                }
            }
            w["jobs"] = {
                "7": [
                    {"id": 71, "name": "unit", "conclusion": "failure"},
                    {"id": 72, "name": "slow", "conclusion": "cancelled"},
                    {"id": 73, "name": "lint", "conclusion": "success"},
                ]
            }
            w["logs"] = {
                "71": f"2030-01-02T03:04:05.6Z {ESC}[31mno space left{ESC}[0m\n2030-01-02T03:04:06Z ##[error]Process ended with 1\n2030-01-02T03:04:07Z Cleaning up"
            }
            w["pulls"] = []
        self.pull(
            "own",
            "a" * 40,
            statusCheckRollup=[
                {
                    "name": n,
                    "status": s,
                    "conclusion": "FAILURE",
                    "detailsUrl": "https://example.com/a/b/actions/runs/7/job/71",
                }
                for n, s in (("unit", "COMPLETED"), *checks)
            ],
        )

    def again(self):
        return self.calls("gh", "run", "rerun")

    def test_the_log_and_a_reason_come_first(self):
        self.ci()
        self.refuses("rerun", 7, "the disk was full", says="nobody has looked at the logs")
        said = self.refuses("rerun", 7, says="read this first")
        self.assertIn("== unit (failure)\nno space left\n##[error]Process ended with 1\nall of it: ", said)
        self.assertIn("GitHub has no log of it", said)
        self.assertNotIn("Cleaning up", said)
        self.assertNotIn("lint", said)
        self.refuses("rerun", 7, "again", says="say in a few words why")
        self.lets("rerun", 7, "the disk was full", "--dry-run", says="would run again: unit, slow")
        self.assertEqual(self.again(), [])
        self.lets("rerun", 7, "the disk was full", says="runs again: unit, slow")
        self.assertEqual(self.again(), [["gh", "run", "rerun", "7", "--failed", "-R", "Acme/app"]])
        # Another attempt has another log.
        self.ci(attempt=2)
        self.refuses("rerun", 7, "the disk was full", says="nobody has looked at the logs")
        self.refuses("rerun", 7, says="read this first")
        self.lets("rerun", 7, "the disk was full", says="this was attempt 2")
        with self.change() as w:
            w["pulls"][0]["state"], w["runs"] = "MERGED", {"own": [{"head_sha": "a", "conclusion": "success", "id": 7}]}
        self.lets("rework", says="    run again: the disk was full")

    def test_not_while_ci_runs(self):
        self.ci(status="in_progress", conclusion=None)
        self.refuses("rerun", 7, says="still in_progress")
        self.ci(checks=[("web", "IN_PROGRESS")])
        self.refuses("rerun", 7, says="CI still runs (web)")
        self.ci(checks=[("mac", "IN_PROGRESS")])
        self.refuses("rerun", 7, says="read this first")

    def test_nothing_failed_or_an_old_commit(self):
        self.ci(conclusion="success")
        self.refuses("rerun", 7, says="nothing in it failed")
        self.ci(sha="b" * 40)
        self.refuses("rerun", 7, says="no open pull request has the commit bbbbbbbb")
        self.ci(sha="b" * 40, event="push")
        self.refuses("rerun", 7, says="read this first")

    def test_a_log_that_cannot_be_read_is_not_read(self):
        self.ci()
        with self.change() as w:
            w["logs"]["71"] = "HTTP 500"
        self.refuses("rerun", 7, says="the log of the job 71 cannot be read")
        self.refuses("rerun", 7, "the disk was full", says="nobody has looked at the logs")

    def test_an_older_gh(self):
        self.ci()
        with self.change() as w:
            w["old_gh"] = True
        self.assertIn("no space left", self.refuses("rerun", 7, says="read this first"))

    def test_watch_names_the_run(self):
        self.ci()
        self.lets("watch", "--once", says="PR 100 failing: unit, run 7")

    def test_logs_say_nothing_to_the_terminal(self):
        self.assertEqual(rerun.readable(f"a{ESC}]0;title\x07b{ESC}[2Jc\r\nd\x08\u65e5\n"), "abc\nd\u65e5\n")
        self.assertEqual(rerun.around("a\nb"), "a\nb")
        self.assertEqual(rerun.around(""), "")
        self.assertEqual(len(rerun.around("\n".join("x" * 90)).splitlines()), rerun.AROUND)


class Conflicts(World):
    settings = ""

    def own(self, branch, files, commit=True):
        """A worktree where `jig work` makes them."""
        folder = self.project().worktrees / branch
        self.sh(self.clone, "git", "worktree", "add", "-q", "--no-track", "-b", branch, str(folder), "origin/main")
        self.commit(folder, files=files) if commit else self.write(folder, files)
        return folder

    def test_nothing(self):
        self.lets("conflicts", says="no conflict\nlooked at: nothing")
        self.lets("conflicts", says="not seen: what Git ignores")

    def test_each_with_each_and_with_the_base(self):
        own = self.own("own", {"app/add.py": "own\n", "new.py": "1\n"}, commit=False)
        self.own("other", {"app/add.py": "other\n"})
        self.own("apart", {"docs/a.md": "z\n"})
        with self.change() as w:
            w["tasks"] = [
                {"id": 1, "branch": "own", "state": "running"},
                {"id": 2, "branch": "later", "state": "waiting"},
            ]
        # A pull request whose commit only GitHub has.
        sub = self.tree("theirs", {"app/sub.py": "theirs\n", "new.py": "2\n"})
        self.sh(
            sub,
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "push",
            "-q",
            "origin",
            "HEAD:refs/pull/100/head",
            "HEAD:refs/pull/102/head",
        )
        head = self.sh(sub, "git", "rev-parse", "HEAD")
        self.pull("theirs", head, files=["app/sub.py", "new.py"], who="you")
        self.pull("old", head, baseRefName="old")
        self.pull("gone", "1" * 40)
        self.pull("own", head)
        self.move_main({"app/sub.py": "main\n"})
        before = [
            self.sh(own, "git", "status", "--porcelain"),
            (own / "app/add.py").read_text(),
            self.sh(self.clone, "git", "count-objects"),
            self.sh(self.clone, "git", "for-each-ref", "refs/heads"),
        ]
        said = self.lets("conflicts")
        self.assertEqual(
            [x for x in said.splitlines() if x.startswith("CONFLICT")],
            [
                "CONFLICT: main and #" + "100 in app/sub.py",
                "CONFLICT: task 1 and other in app/add.py",
                "CONFLICT: task 1 and #" + "100 in new.py",
            ],
        )
        self.assertIn("NOT LOOKED AT: task 2: it has no files yet", said)
        self.assertIn("NOT LOOKED AT: #" + "101: it goes into old", said)
        self.assertIn("NOT LOOKED AT: #" + "102: GitHub has another commit", said)
        self.assertIn("looked at: task 1, apart, other, #" + "100\n", said)
        self.assertNotIn("no conflict", said)
        self.assertEqual(
            before,
            [
                self.sh(own, "git", "status", "--porcelain"),
                (own / "app/add.py").read_text(),
                self.sh(self.clone, "git", "count-objects"),
                self.sh(self.clone, "git", "for-each-ref", "refs/heads"),
            ],
        )

    def test_a_pull_request_of_a_task_without_a_worktree(self):
        t = self.tree("theirs", {"app/sub.py": "theirs\n"})
        self.pull("task-1", self.sh(t, "git", "rev-parse", "HEAD"))
        with self.change() as w:
            w["tasks"] = [{"id": 1, "branch": "task-1", "state": "passed"}]
        self.move_main({"app/sub.py": "main\n"})
        self.lets("conflicts", says="CONFLICT: main and task 1 in app/sub.py")

    def test_a_merge_that_is_not_committed_is_no_conflict(self):
        own = self.own("own", {"app/sub.py": "own\n"})
        self.move_main({"app/sub.py": "main\n"})
        self.lets("conflicts", says="CONFLICT: main and own in app/sub.py")
        self.sh(own, "git", "fetch", "-q", "origin")
        self.sh(own, "git", "merge", "-q", "origin/main", ok=True)
        self.write(own, {"app/sub.py": "both\n"})
        self.lets("conflicts", says="no conflict")
        self.assertTrue(self.sh(own, "git", "rev-parse", "MERGE_HEAD"))

    def test_watching_says_only_what_changes(self):
        said = []
        looks = [
            ({("a", "b"): ["x"]}, {}, ["a", "b"]),
            RuntimeError("no network"),
            ({("a", "b"): ["x"]}, {}, []),
            ({}, {"b": "gone"}, ["a"]),
            ({}, {}, ["a", "b"]),
            KeyboardInterrupt(),
        ]
        with (
            unittest.mock.patch.object(conflicts, "look", side_effect=looks),
            unittest.mock.patch("time.sleep"),
            unittest.mock.patch("builtins.print", lambda *a, **k: said.append(a[0])),
        ):
            self.assertRaises(KeyboardInterrupt, conflicts.conflicts, None, True)
        self.assertEqual(
            [said[0], *said[3:]],
            ["CONFLICT: a and b in x", "conflicts failed: no network", "NOT LOOKED AT: b: gone", "over: a and b"],
        )


if __name__ == "__main__":
    unittest.main()
