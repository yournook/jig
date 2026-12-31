"""Two that begin at once never get the same file, in whatever order their steps come."""

import unittest

from orders import Orders


class Begin(Orders):
    def one_of_two(self, *command):
        """Lets somebody else begin on the same file before each step of a command."""
        other = ("work", "two", "--kind", "feature", "--touches", "app", "--brief", self.brief)
        later = []

        def act(points):
            # The lock of the first one lets the second one go on only after it.
            later.append(True) if points.locked else self.jig(*other)

        for at, _ in self.each_point(act, command):
            if later:
                later.clear()
                self.jig(*other)
            state = self.project().state
            trees = self.project().git.worktrees()
            got = [b for b in state.names("claims") if b in trees]
            self.assertEqual(len(got), 1, f"{command[0]}, step {at}: {got}")

    def test_an_agent(self):
        self.one_of_two("work", "one", "--kind", "feature", "--touches", "app/add.py", "--brief", self.brief)

    def test_a_claim(self):
        self.tree("one", {"app/add.py": "x = 1\n"})
        self.one_of_two("claim", "one", "--touches", "app/add.py")

    def test_a_task(self):
        self.lets("install")
        self.one_of_two("start", "12", "--kind", "feature", "--touches", "app/add.py")

    def test_beginning_can_stop_anywhere(self):
        def end(said, code):
            self.assertEqual(code, 0, said)
            self.assertEqual(self.project().state.get("claims", "one")["touches"], ["app/add.py"], said)
            self.assertTrue((self.top / "code/app.worktrees/one").is_dir(), said)

        self.stops("work", "one", "--kind", "feature", "--touches", "app/add.py", "--brief", self.brief, end=end)

    def test_an_issue_never_gets_two_tasks(self):
        self.lets("install")

        def end(said, code):
            self.assertEqual(len(self.now()["tasks"]), 1, said)
            if not self.project().state.names("claims"):
                self.assertIn("jig claim task-1 --kind feature --touches app/add.py", said)

        self.stops("start", "12", "--kind", "feature", "--touches", "app/add.py", end=end)


if __name__ == "__main__":
    unittest.main()
