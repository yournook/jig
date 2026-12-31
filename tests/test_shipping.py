"""What `finish`, `check`, `ship`, `open`, and `push` refuse, with a case that is let through for each."""

from pathlib import Path

from world import World


class Check(World):
    settings = """
evidence = []
[[check]]
name = "count"
command = "echo x >> ../count && test ! -e broken"
[[check]]
name = "tidy"
command = "touch left"
only = ["web/**"]
[[forbid]]
pattern = "TODO"
only = ["app/**"]
reason = "finish it"
[[forbid]]
pattern = "(?i)closes"
in = ["commit"]
reason = "only a pull request closes an issue"
[[forbid]]
pattern = "secret"
in = ["pull_request"]
reason = "keep it"
[[forbid]]
files = ["VERSION"]
reason = "only at a release"
"""

    def counted(self):
        return len((self.top / "trees" / "count").read_text().split())

    def test_the_change_and_its_texts(self):
        t = self.tree("own")
        self.refuses("check", t, says="it changes nothing")
        self.commit(t, files={"app/add.py": "x = 1\n"})
        self.lets("check", t)
        for files, says in (
            ({"app/add.py": "TODO\n"}, "app/add.py: finish it"),
            ({"VERSION": "2\n"}, "VERSION: only at a release"),
            ({"broken": ""}, "count fails"),
            ({"web/a.js": "q"}, "tidy changes files"),
        ):
            t = self.tree("t" + says[:3], files)
            self.refuses("check", t, says=says)
        t = self.tree("message", {"docs/a.md": "TODO\n"})
        self.commit(t, "Closes it", {"docs/b.md": "x\n"})
        self.refuses("check", t, says="only a pull request closes an issue")
        body = self.top / "body"
        body.write_text("a secret")
        self.refuses("check", self.top / "trees" / "own", "--body", body, says="the text of the pull request: keep it")

    def test_finish_sees_what_is_not_committed(self):
        t = self.tree("own")
        self.write(t, {"app/new.py": "# TODO\n"})
        self.refuses("step", t, says="NOT FINISHED: app/new.py: finish it")
        self.write(t, {"app/new.py": "x = 1\n"})
        self.lets("step", t, says="nothing that a machine can find is left")

    def test_a_check_that_passed_does_not_run_again(self):
        t = self.tree("own", {"app/add.py": "x = 1\n"})
        self.lets("check", t)
        self.lets("check", t)
        self.assertEqual(self.counted(), 1)
        self.commit(t, files={"app/add.py": "x = 2\n"})
        self.lets("check", t)
        self.assertEqual(self.counted(), 2)
        # With something that is not committed, no earlier result counts, and no pull request opens.
        self.write(t, {"app/add.py": "x = 3\n"})
        self.refuses("check", t, says="something is not committed")
        self.lets("step", t)
        self.lets("step", t)
        self.assertEqual(self.counted(), 4)

    def test_a_work_that_left_main_twice(self):
        # Two branches that each took in the other one have two points at which they left.
        a, b = self.tree("a", {"app/add.py": "x = 1\n"}), self.tree("b", {"app/sub.py": "x = 5\n"})
        first = self.sh(a, "git", "rev-parse", "HEAD")
        self.sh(a, "git", "merge", "-q", "-m", "m", "b")
        self.sh(b, "git", "merge", "-q", "-m", "m", first)
        self.commit(a, files={"docs/a.md": "x\n"})
        self.sh(self.clone, "git", "merge", "-q", "--ff-only", "b")
        self.sh(self.clone, "git", "push", "-q", "origin", "main")
        self.refuses("check", a, says="there is more than one point at which it left main")

    def test_conflicts_with_other_pull_requests(self):
        other = self.tree("other", {"app/add.py": "y = 1\n"})
        head = self.sh(other, "git", "rev-parse", "HEAD")
        t = self.tree("own", {"app/add.py": "x = 1\n"})
        self.pull("other", head, who="you")
        self.lets("check", t, says="NOTE: it conflicts with #" + "100 in app/add.py")
        self.pull("own", head)
        self.lets("check", t)
        self.pull("elsewhere", head, baseRefName="old")
        self.lets("check", t)
        self.pull("mine", head)
        self.refuses("check", t, says="it conflicts with #" + "103 in app/add.py")
        self.pull("gone", "1" * 40)
        self.refuses("check", t, says="nobody knows whether it conflicts with #" + "104")

    def test_a_correction_needs_a_test(self):
        t = self.tree("own", {"app/add.py": "x = 1\n"})
        self.lets("claim", "own", "--touches", "app/add.py", "--kind", "bug-fix")
        self.refuses("check", t, says="a correction without a test")
        self.lets("note", "no-test", t, "only the text of a message")
        self.lets("check", t, says="no test:")
        self.commit(t, files={"tests/test_add.py": "x = 1\n"})
        self.lets("check", t)


class Ship(World):
    settings = "evidence = []\ncheck = []\n[work]\nrequire_milestone = true\n[pull_request]\nauto_merge = ['One']\nmerge_method = 'squash'\n"

    def setUp(self):
        super().setUp()
        self.lets("install")
        self.lets("start", 12, "--kind", "feature", "--touches", "app/add.py")
        self.folder = Path(self.now()["tasks"][0]["worktree"])
        self.commit(self.folder, files={"app/add.py": "x = 1\n"})
        self.text = self.top / "text"
        self.text.write_text("Fixes #" + "12")

    def test_the_state_of_the_task(self):
        self.refuses("ship", 1, self.text, says="the task is running")
        self.finish_task(1)
        self.commit(self.folder, files={"app/add.py": "x = 2\n"})
        self.refuses("ship", 1, self.text, says="nook task recheck 1 --yes")
        self.finish_task(1)
        self.lets("ship", 1, self.text, says="it merges by itself once CI has passed")
        self.assertEqual(self.calls("gh", "pr", "merge")[0][4:6], ["--auto", "--squash"])
        # Another commit may only follow once something is wrong.
        self.commit(self.folder, files={"app/add.py": "x = 3\n"})
        self.finish_task(1)
        self.refuses("ship", 1, self.text, says="NOT PUSHED: CI has not failed")
        with self.change() as w:
            w["pulls"][0]["mergeable"] = "CONFLICTING"
        self.lets("ship", 1, self.text)

    def test_the_title_that_the_pull_request_will_have(self):
        (self.clone / "jig.toml").write_text(
            '[[evidence]]\nname = "review"\nbelongs_to = "patch"\n[[forbid]]\npattern = "Issue 12|Renamed"\nin = ["pull_request"]\nreason = "a bad title"\n'
        )
        self.allow()
        self.finish_task(1)
        self.refuses("ship", 1, self.text, says="a bad title")
        with self.change() as w:
            w["tasks"][0]["issue"]["title"] = "Fine"
        self.assertNotIn("a bad title", self.jig("ship", 1, self.text)[1])
        with self.change() as w:
            w["tasks"][0]["pull_request"] = {"title": "Renamed"}
        self.assertIn("a bad title", self.jig("ship", 1, self.text)[1])

    def test_the_milestone(self):
        self.finish_task(1)
        self.text.write_text("No number.")
        self.refuses("ship", 1, self.text, says="does not name #" + "12")
        self.text.write_text("A part of #" + "12.")
        self.refuses("ship", 1, self.text, says="give --milestone")
        self.lets("ship", 1, self.text, "--milestone", "Two", says="a person merges it")

    def test_a_worktree_that_is_gone(self):
        self.finish_task(1)
        with self.change() as w:
            w["tasks"][0]["worktree"] = str(self.top / "nowhere")
        self.refuses("ship", 1, self.text, says="the worktree of the task is not there")

    def test_the_base_branch_is_never_pushed(self):
        t = self.tree("own", {"app/sub.py": "x = 5\n"})
        self.refuses("open", t, "main", "T", self.text, says="main is the base branch")

    def test_push_needs_the_commit_that_is_there(self):
        t = self.tree("own", {"app/sub.py": "x = 5\n"})
        bad = {"name": "a", "status": "COMPLETED", "conclusion": "FAILURE"}
        self.pull("own", "1" * 40, statusCheckRollup=[bad])
        self.refuses("push", t, "own", "a wrong number", says="what is on GitHub is not below this commit")
        with self.change() as w:
            w["pulls"][0]["headRefOid"] = self.sh(t, "git", "rev-parse", "HEAD")
        self.refuses("push", t, "own", "a wrong number", says="on GitHub already")
        self.commit(t, files={"app/sub.py": "x = 6\n"})
        self.lets("push", t, "own", "a wrong number", "--dry-run", says="would push")
        self.lets("push", t, "own", "a wrong number", says="pushed")
