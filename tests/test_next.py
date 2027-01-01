"""What comes next: a table of all states, the plan, and the same in a repository."""

import unittest
from pathlib import Path

from world import World

from jig import next, plan
from jig.next import Seen, step
from jig.run import Refused

OWN = {"name": "own", "folder": "/w", "branch": "own"}
TASK = {"name": "task 3", "folder": "/w", "branch": "b", "task": 3, "state": "needs_review"}
LEFT = {**TASK, "state": "passed", "left_to_nook": True}
PULL = {**OWN, "pull": 7}


class Steps(unittest.TestCase):
    TABLE = (
        # A task, by the state that nook gives it.
        ({**TASK, "state": "running"}, "WAIT", ()),
        ({**TASK, "state": "failed", "gates_failed": ("test",)}, "NOW", ("nook task fix 3",)),
        ({**TASK, "state": "error"}, "NOW", ("nook status 3",)),
        ({**TASK, "state": "frozen"}, "UNKNOWN", ("nook status 3",)),
        ({**TASK, "folder": ""}, "UNKNOWN", ("git worktree list",)),
        # The way to a pull request, in its order: each line lacks one thing less.
        (
            {**TASK, "clean": False, "agree": ("ui",), "found_real": True, "behind": True, "lacks": ("a",)},
            "NOW",
            ("git -C /w status --short",),
        ),
        (
            {**TASK, "agree": ("ui",), "found_real": True, "behind": True, "lacks": ("a",)},
            "PERSON",
            ("jig agree",),
        ),
        ({**TASK, "suggested": True, "found_real": True, "lacks": ("a",)}, "PERSON", ("jig decide",)),
        ({**TASK, "found_real": True, "behind": True, "lacks": ("a",)}, "NOW", ('nook task resume 3 "$(cat FILE)"',)),
        ({**TASK, "behind": True, "lacks": ("a", "b")}, "NOW", ("git -C /w merge --no-edit origin/main",)),
        ({**TASK, "lacks": ("a", "b"), "gates_on_tip": False}, "NOW", ("a", "b")),
        ({**TASK, "gates_on_tip": False}, "NOW", ("nook task recheck 3 --yes",)),
        (TASK, "NOW", ("jig ship 3 FILE",)),
        # One of which the settings say that nook alone decides.
        ({**LEFT, "clean": False}, "NOW", ("git -C /w status --short",)),
        ({**LEFT, "agree": ("ui",), "found_real": True, "behind": True, "lacks": ("a",)}, "WAIT", ()),
        ({**LEFT, "needs": (("push_failed", "x"),)}, "NOW", ("nook task pr 3",)),
        ({**LEFT, "needs": (("earlier_changed", "x"), ("push_failed", "y"))}, "PERSON", ("nook status 3",)),
        (
            {**LEFT, "gates_on_tip": False, "found_real": True, "behind": True, "lacks": ("a",)},
            "NOW",
            ("nook task recheck 3 --yes",),
        ),
        ({**LEFT, "pull": 7}, "PERSON", ("gh pr view 7 --web",)),
        (OWN, "NOW", ('jig open /w own "TITLE" FILE',)),
        ({**OWN, "found_real": True}, "NOW", ("jig review /w FILE",)),
        ({**OWN, "changed": False}, "WAIT", ()),
        # Agents of the lead.
        ({**OWN, "onto": "base", "changed": False}, "WAIT", ()),
        ({**OWN, "onto": "base", "clean": False}, "NOW", ('jig take own "MESSAGE"',)),
        ({**OWN, "parts": ("part",), "clean": False}, "WAIT", ()),
        # An open pull request with the last commit.
        ({**PULL, "ci": "running", "conflicts": True}, "WAIT", ()),
        ({**PULL, "conflicts": True}, "NOW", ("git -C /w merge --no-edit origin/main",)),
        ({**PULL, "folder": "", "conflicts": True}, "NOW", ("jig way merge-conflict",)),
        ({**PULL, "ci": "failed", "runs": ("8", "9")}, "NOW", ("jig rerun 8", "jig rerun 9")),
        ({**PULL, "ci": "failed"}, "NOW", ("gh pr checks 7",)),
        ({**PULL, "ci": "failed", "runs": ("8",), "logs_read": True}, "NOW", ("jig way failed-ci",)),
        (
            {**TASK, "state": "passed", "pull": 7, "ci": "failed", "runs": ("8",), "logs_read": True},
            "NOW",
            ("nook task fix 3",),
        ),
        ({**PULL, "changes_asked": True}, "NOW", ("gh pr view 7 --comments",)),
        ({**PULL, "question": True, "merges_itself": True}, "PERSON", ("jig decide",)),
        ({**PULL, "merges_itself": True}, "WAIT", ()),
        (PULL, "PERSON", ("gh pr view 7 --web",)),
        # One with an older commit.
        ({**PULL, "pull_on_tip": False, "ci": "running"}, "WAIT", ()),
        ({**PULL, "pull_on_tip": False}, "UNKNOWN", ("git -C /w log --oneline origin/main..HEAD",)),
        ({**PULL, "pull_on_tip": False, "ci": "failed", "lacks": ("a",)}, "NOW", ("a",)),
        ({**PULL, "pull_on_tip": False, "ci": "failed"}, "NOW", ('jig push /w own "WHY"',)),
        ({**TASK, "pull": 7, "pull_on_tip": False, "conflicts": True}, "NOW", ("jig ship 3 FILE",)),
    )

    def test_each_state_has_one_step(self):
        for given, who, commands in self.TABLE:
            found = step(Seen(**given))
            self.assertEqual((found.who, found.commands), (who, commands), given)
            self.assertIn(found.rank, next.ORDER)
            self.assertEqual(found, step(Seen(**given)))


def issue(number, touches, after=(), kind="feature"):
    return {"number": number, "kind": kind, "touches": [touches], "after": list(after)}


class Plans(unittest.TestCase):
    TRACKED = ["app/a.py", "app/b.py", "docs/a.md"]

    def test_what_does_not_fit(self):
        for issues, says in (
            ([issue(1, "app/a.py"), issue(2, "app")], "#1 and #2 may run at the same time, and both change app"),
            ([issue(1, "app/a.py", [2]), issue(2, "app/b.py", [1])], "#1, #2 wait for each other"),
            ([issue(1, "app/a.py", [9])], "after #9, which is not in the plan"),
            ([issue(1, "app/a.py", kind="magic")], "there is no kind magic"),
            ([issue(1, "lib/a.py")], "is not in the repository"),
            ([issue(1, "docs")], "too wide"),
            ([issue(1, "app/a.py"), issue(1, "app/b.py")], "#1 is there twice"),
        ):
            said = plan.wrong(issues, self.TRACKED, ["docs"])
            self.assertIn(says, "\n".join(said), issues)

    def test_what_fits(self):
        # One is behind the other, also with one between them, and an earlier one makes the folder.
        chain = [
            issue(1, "app/a.py"),
            issue(2, "docs/a.md", [1]),
            issue(3, "app/a.py", [2]),
            issue(4, "app/new", [1]),
            issue(5, "app/new/x.py", [4]),
        ]
        self.assertEqual(plan.wrong(chain, self.TRACKED), [])
        self.assertEqual([[i["number"] for i in row] for row in plan.waves(chain)], [[1], [2, 4], [3, 5]])

    def test_what_can_begin(self):
        row = [issue(1, "a"), issue(2, "b", [1]), issue(3, "c"), issue(4, "d", [2])]
        numbers = lambda closed, at_work: [i["number"] for i in plan.ready(row, closed, at_work)]  # noqa: E731
        self.assertEqual(numbers(set(), set()), [1, 3])
        self.assertEqual(numbers({1}, {3}), [2])
        self.assertEqual(plan.command(issue(1, "a b")), "jig start 1 --kind feature --touches 'a b'")

    def test_the_form(self):
        good = '[[issue]]\nnumber = 1\nkind = "feature"\ntouches = ["a"]\n'
        self.assertEqual(plan.parse(good), [issue(1, "a")])
        for text, says in (
            ("x = 1", "nothing but"),
            ("[[issue", "no valid TOML"),
            (good + "effort = 1", "`effort` is missing or wrong"),
            ('[[issue]]\nnumber = 1\nkind = "feature"', "`touches` is missing"),
            (good + 'after = ["2"]', "`after` is missing or wrong"),
        ):
            self.assertRaisesRegex(Refused, says, plan.parse, text)


class InARepository(World):
    settings = 'check = []\n[work]\nmin_free_gb = 0\nmax_tasks = 2\n[[evidence]]\nname = "review"\nbelongs_to = "patch"\n[[evidence]]\nname = "slow"\nbelongs_to = "commit"\ncommand = "echo fine"\n'

    def plan(self, text, *more):
        file = self.top / "plan.toml"
        file.write_text(text)
        return ("plan", file, *more)

    def test_from_a_plan_to_the_merge(self):
        self.lets("install")
        self.lets("next", says="nothing is open")
        self.refuses("plan", says="there is no plan")
        entry = '[[issue]]\nnumber = {}\nkind = "feature"\ntouches = ["{}"]\n'
        two = entry.format(12, "app/add.py") + entry.format(13, "app/add.py")
        self.refuses(*self.plan(two), says="NOT PLANNED: #" + "13: GitHub does not give it")
        self.issue(13)
        self.refuses(*self.plan(two), says="may run at the same time")
        self.refuses("plan", says="there is no plan")
        self.lets(*self.plan(two + "after = [12]\n"), says="wave 2")
        self.refuses(
            "start", 13, "--kind", "feature", "--touches", "app/add.py", says="the plan puts it behind #" + "12"
        )
        said = self.lets("next", says="jig start 12 --kind feature --touches app/add.py")
        self.assertNotIn("start 13", said)
        self.issue(1, body="- [ ] #" + "12\n- [ ] #" + "13\n- [ ] #" + "14\n")
        self.lets("goal", 1)
        self.lets("plan", says="the plan does not: #" + "14")
        self.lets("start", 12, "--kind", "feature", "--touches", "app/add.py")
        self.assertNotIn("start 12", self.lets("next", says="WAIT     task 1: nook has it"))

        folder = Path(self.now()["tasks"][0]["worktree"])
        self.commit(folder, files={"app/add.py": "x = 1\n"})
        self.finish_task(1)
        said = self.lets("next", "1", says=f"jig review {folder} FILE, round 1 of 2")
        self.assertIn(f"jig evidence slow {folder}", said)
        self.assertNotIn("the project", said)
        self.reviewed(folder, "real: It is one", "shown by: any call of the function", says="1 real")
        self.lets("next", "task 1", says='nook task resume 1 "$(cat FILE)"')
        self.commit(folder, files={"app/add.py": "x = 2\n"})
        self.reviewed(folder)
        self.lets("evidence", "slow", folder)
        self.lets("next", folder, says="nook task recheck 1 --yes")
        self.finish_task(1)
        self.lets("next", folder, says="jig ship 1 FILE")
        text = self.top / "text.md"
        text.write_text("Closes #" + "12")
        self.lets("ship", 1, text)
        with self.change() as w:
            w["pulls"][0]["statusCheckRollup"] = [
                {
                    "name": "a",
                    "status": "COMPLETED",
                    "conclusion": "FAILURE",
                    "detailsUrl": "https://x/actions/runs/5/job/6",
                }
            ]
            w["run"]["5"] = {
                "id": 5,
                "run_attempt": 1,
                "status": "completed",
                "conclusion": "failure",
                "event": "pull_request",
                "head_sha": w["pulls"][0]["headRefOid"],
            }
            w["jobs"]["5"] = [{"id": 6, "name": "a", "conclusion": "failure"}]
            w["logs"]["6"] = "it broke"
        self.lets("next", 1, says="jig rerun 5")
        self.refuses("rerun", 5, says="it broke")
        self.lets("next", 1, says="nook task fix 1")
        with self.change() as w:
            w["pulls"][0]["statusCheckRollup"] = []
        self.lets("next", 1, says="can be merged")
        self.issue(12, state="CLOSED")
        with self.change() as w:
            w["pulls"][0]["state"] = "MERGED"
            w["tasks"][0]["state"] = "cleaned"
        self.sh(self.clone, "git", "worktree", "remove", str(folder))
        said = self.lets("next", says="jig merged 12")
        self.assertIn("jig start 13", said)
        self.lets("plan", "--off")
        self.lets("next", says="jig plan FILE")

    def test_what_belongs_to_the_project(self):
        with self.change() as w:
            w["main_runs"] = [
                {"databaseId": 9, "conclusion": "success", "name": "Old"},
                {"databaseId": 8, "conclusion": "failure", "name": "Old"},
                {"databaseId": 7, "conclusion": "failure", "name": "CI"},
            ]
        said = self.lets("next", says="jig rerun 7")
        self.assertNotIn("rerun 8", said)
        self.lets("stop")
        self.lets("next", says="jig stop --off")
        for n in range(10):
            self.pull(f"b{n}", state="MERGED")
        self.lets("next", says="jig rework 10")
        self.lets("rework")
        self.assertNotIn("jig rework", self.lets("next"))
        self.refuses("next", "nothing", says="no open work is nothing")

    def test_what_cannot_be_looked_at_is_said(self):
        self.lets("install")
        self.lets("start", 12, "--kind", "feature", "--touches", "app/add.py")
        with self.change() as w:
            w["tasks"][0]["state"] = "needs_review"
            del w["tasks"][0]["checks"]
        self.lets("next", says="UNKNOWN  task 1: it could not be looked at")


if __name__ == "__main__":
    unittest.main()
