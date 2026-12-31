"""Numbers for work that is to make something faster: what counts, and what the pull request says."""

import sys
import unittest

from world import ROOT, World

from jig import measure


class Judge(unittest.TestCase):
    def test_only_ranges_that_do_not_touch_count(self):
        for before, after, says in (
            ([10, 12], [7, 9], "less"),
            ([10, 12], [7, 10], "not clear"),
            ([10, 30, 30], [5, 5, 11], "not clear"),
            ([5, 6], [7, 9], "more"),
            ([0, 0], [0, 0], "not clear"),
        ):
            self.assertEqual(measure.judge(before, after), says, (before, after))

    def test_the_turns(self):
        self.assertEqual("".join(x[0] for x in measure.order(4)), "baabbaab")


class Measure(World):
    settings = "check = []\nevidence = []\n"
    COUNT = (sys.executable, "-c", "import app.add as a; print('steps:', a.steps)")

    def setUp(self):
        super().setUp()
        self.move_main({"app/add.py": "steps = 50\n"})
        self.tree_ = self.tree("own", {"app/add.py": "steps = 20\n"})
        self.lets("claim", "own", "--kind", "performance", "--touches", "app/add.py")
        self.text = self.top / "text"
        self.text.write_text("Fewer steps.")

    def measure(self, *more, command=COUNT):
        return ("measure", self.tree_, "--by", "output", "--times", 5, *more, "--", *command)

    def test_a_pull_request_needs_a_clear_gain_for_its_commit(self):
        t = self.tree_
        self.refuses("check", t, says="no measurement of this commit: jig measure")
        self.lets("next", "own", says="jig measure")
        self.lets(*self.measure(), says="Clearly less")
        self.lets("check", t, says="ready")
        self.commit(t, files={"app/add.py": "steps = 70\n"})
        self.refuses("check", t, says="no measurement of this commit")
        self.lets(*self.measure(), says="Clearly more")
        self.refuses("check", t, says="no measurement shows a gain")
        self.commit(t, files={"app/add.py": "steps = 30\n"})
        self.lets(*self.measure())
        self.lets(*self.measure(command=(sys.executable, "-c", "print(5)")), says="Not clear")
        self.lets("open", t, "own", "Fewer steps", self.text)
        call = self.calls("gh", "pr", "create")[0]
        with open(call[call.index("--body-file") + 1]) as f:
            body = f.read()
        self.assertTrue(body.startswith("Fewer steps.\n"))
        for part in (
            "| 50 | 50 to 50 | 5 |",
            "| 30 | 30 to 30 | 5 |",
            "Clearly less",
            "Not clear",
            "2 more were made on this branch, and 1 of them",
        ):
            self.assertIn(part, body)

    def test_two_programs(self):
        for name, n in (("old", 9), ("new", 4)):
            (self.top / name).write_text(f"print({n})\n")
        two = ("--before", self.top / "old", "--after", self.top / "new")
        self.lets(*self.measure(*two, command=(sys.executable, "{}")), says="Clearly less")
        self.refuses(*self.measure(*two), says="{} in the command")
        self.refuses(
            *self.measure("--before", self.top / "old", "--after", self.top / "old", command=("{}",)),
            says="are the same program",
        )

    def test_a_queue_in_the_command_does_not_wait_for_the_place_of_the_measurement(self):
        (self.clone / "jig.toml").write_text(self.settings + "[[queue]]\nname = 'measure'\nslots = 1\n")
        inner = (
            sys.executable,
            str(ROOT / "bin" / "jig"),
            "-C",
            self.clone,
            "queue",
            "--kind",
            "measure",
            "--",
            "echo",
        )
        self.lets(*self.measure("--limit", 60, command=(*inner, "7")), says="Not clear")

    def test_what_is_no_measurement(self):
        self.refuses(*self.measure(command=("no-such-program",)), says="no-such-program cannot be started")
        self.refuses(*self.measure(command=("false",)), says="before the change, it ended with 1")
        self.refuses(*self.measure(command=("true",)), says="the command prints no number")
        self.refuses(*self.measure("--times", 2), says="fewer than 5 runs")
        self.refuses(*self.measure("--before", "own"), says="are the same commit")
        self.write(self.tree_, {"new": ""})
        self.refuses(*self.measure(), says="something is not committed")
        self.assertEqual(self.project().state.names("measures"), [])
        self.assertEqual(len(self.project().git.out("worktree", "list").splitlines()), 2)

    def test_the_section_is_replaced_and_the_rest_stays(self):
        self.lets(*self.measure())
        project = self.project()
        git = project.at(self.tree_)
        once = measure.with_numbers(project, git, "Above.")
        self.assertEqual(measure.with_numbers(project, git, once), once)
        self.assertTrue(measure.with_numbers(project, git, once + "Below.").endswith(f"{measure.END}\nBelow."))


if __name__ == "__main__":
    unittest.main()
