"""Work that has to be alone, and work that comes back to another branch, in a real repository."""

import unittest

from world import World


class Alone(World):
    settings = "check = []\nevidence = []\n[work]\nmin_free_gb = 0\nmax_files = 1\n"

    def setUp(self):
        super().setUp()
        self.brief = self.top / "brief"
        self.brief.write_text("x")

    def work(self, branch, path, *more):
        return ("work", branch, "--kind", "feature", "--touches", path, "--brief", self.brief, *more)

    def test_alone_needs_that_nothing_else_is_under_way(self):
        self.refuses(*self.work("wide", "app"), says="NOT MADE: `app` is too wide: it has 3 files")
        self.lets(*self.work("small", "docs/a.md"))
        self.refuses(*self.work("wide", "app", "--alone"), says="first these have to end: the worktree small")
        self.sh(self.clone, "git", "worktree", "remove", str(self.top / "code/app.worktrees/small"))
        self.lets(*self.work("wide", "app", "--alone"))
        self.refuses(*self.work("small2", "docs/a.md"), says="the worktree wide works alone until it has ended")
        self.lets(*self.work("part", "app/sub.py", "--onto", "wide"))

    def test_the_plan_puts_it_alone_and_next_waits(self):
        self.issue(13)
        file = self.top / "plan.toml"
        text = (
            '[[issue]]\nnumber = 12\nkind = "feature"\ntouches = ["docs/a.md"]\n'
            '[[issue]]\nnumber = 13\nkind = "refactoring"\ntouches = ["app"]\nalone = true\n'
        )
        file.write_text(text)
        self.refuses("plan", file, says="#" + "13 works alone, and #" + "12 may run at the same time")
        file.write_text(text + "after = [12]\n")
        self.lets("plan", file)
        self.issue(12, state="CLOSED")
        self.lets("next", says="jig start 13 --kind refactoring --alone --touches app")
        self.lets(*self.work("small", "docs/a.md"))
        self.lets(
            "next", says="#" + "13 is next in the plan, but it has to be alone, and the worktree small is under way"
        )

    def test_what_is_claimed_for_nothing_is_said_before_the_pull_request(self):
        t = self.tree("own", {"app/add.py": "x = 1\n"})
        self.lets("claim", "own", "--kind", "feature", "--touches", "app/add.py", "app/sub.py")
        said = self.lets("check", t, says="claimed, and not changed: app/sub.py")
        command = said.split("jig claim ")[1].splitlines()[0].split()
        self.lets("claim", *command)
        self.assertNotIn("not changed", self.lets("check", t))
        self.assertEqual(self.project().state.get("claims", "own")["kind"], "feature")


class Together(World):
    """A long branch with commits of its own, and worktrees that come back to it."""

    settings = "check = []\nevidence = []\n[work]\nmin_free_gb = 0\nmax_agents = 1\n"

    def setUp(self):
        super().setUp()
        self.trees = self.top / "code" / "app.worktrees"
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", "all", str(self.trees / "all"), "origin/main")
        self.commit(
            self.trees / "all",
            files={"web/a.js": "1\n", "app/add.py": "x = 1\n", "app/sub.py": "x = 2\n", "docs/a.md": "z\n"},
        )
        self.lets("claim", "all", "--touches", "app", "web", "docs/a.md")
        self.lets("install")

    def part(self, branch, files=None, commit=False):
        folder = self.trees / branch
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", branch, str(folder), "all")
        self.write(folder, files or {})
        return self.commit(folder) if commit else folder

    def test_only_what_differs_from_it_counts(self):
        one, two = self.part("one", {"app/add.py": "x = 3\n"}), self.part("two", {"app/sub.py": "x = 4\n"})
        self.part("three", {"app/sub.py": "x = 5\n"})
        # The long branch goes on meanwhile.
        self.commit(self.trees / "all", files={"web/b.js": "2\n"})
        self.lets("claim", "one", "--onto", "all", "--touches", "app/add.py", says="claimed")
        # Nobody has claimed for `three` yet, and Git shows what it was made from.
        self.refuses("claim", "two", "--onto", "all", says="NOT CLAIMED: the worktree three changes app/sub.py too")
        self.sh(self.trees / "three", "git", "checkout", "-q", "app/sub.py")
        self.lets("claim", "one", "two", "--onto", "all", says="claimed: two")
        self.assertEqual(self.project().state.get("claims", "two")["touches"], ["app/sub.py"])
        for folder in (one, two):
            self.sh(folder, "git", "commit", "-qam", "Change it")
        self.write(self.trees / "three", {"app/sub.py": "x = 5\n"})
        self.refuses("claim", "three", "--onto", "all", says="the worktree two changes app/sub.py too")
        self.assertIn(
            "nobody said what three changes",
            self.sh(self.trees / "three", "git", "commit", "-qam", "x", ok=True).stderr,
        )
        self.assertNotIn("OVERLAP: the worktree all", self.lets("watch", "--once"))
        self.lets("take", "one", says="one is in all")

    def test_a_new_file_in_folders_that_are_new_too_can_be_claimed(self):
        self.part("one", {"app/new/deep/part.py": "x = 1\n"})
        self.lets("claim", "one", "--onto", "all")
        self.assertEqual(self.project().state.get("claims", "one")["touches"], ["app/new/deep/part.py"])

    def test_it_stays_inside_of_the_other_branch(self):
        self.part("one", {"docs/b.md": "x\n"})
        said = self.refuses("claim", "one", "--onto", "all", says="docs/b.md is outside of what all changes")
        self.lets("claim", *said.split("jig claim ")[1].split())
        self.lets("claim", "one", "--onto", "all")
        self.part("two")
        self.refuses("claim", "two", "--onto", "all", says="it has changed nothing in all yet")
        self.refuses("claim", "two", "--onto", "nowhere", says="there is no branch nowhere")
        self.refuses("claim", "two", says="say what it changes")

    def test_a_branch_of_its_own_still_overlaps(self):
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", "other", str(self.trees / "other"), "origin/main")
        self.commit(self.trees / "other", files={"app/add.py": "x = 9\n"})
        self.refuses("claim", "other", "--touches", "app/add.py", says="the worktree all changes app app/add.py too")


if __name__ == "__main__":
    unittest.main()
