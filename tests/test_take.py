"""Taking in the work of an agent, and what the kind of a piece of work asks of it."""

import contextlib
import io
import unittest
import unittest.mock

from world import World

from jig import evidence, kinds, settings, take
from jig.git import Git
from jig.run import Refused


class Take(World):
    settings = "[work]\nmin_free_gb = 0\n[[check]]\nname = 'no-bad'\ncommand = '! grep -q bad app/sub.py'\n[[forbid]]\npattern = 'robot'\nin = ['commit']\nreason = 'no robot'\n"

    def setUp(self):
        super().setUp()
        self.trees = self.top / "code" / "app.worktrees"
        self.base, self.part = self.trees / "base", self.trees / "part"
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", "base", str(self.base), "origin/main")
        self.lets("claim", "base", "--touches", "app", "--kind", "feature")
        brief = self.top / "brief"
        brief.write_text("x")
        self.lets("work", "part", "--kind", "feature", "--touches", "app/sub.py", "--brief", brief, "--onto", "base")

    def test_it_arrives_and_leaves_nothing_behind(self):
        self.lets("install")
        self.lets("next", says="its agent has changed nothing yet")
        self.refuses("take", "part", "Make x two", says="it changes nothing yet")
        self.write(self.part, {"app/sub.py": "x = 2\n"})
        self.lets("next", says='jig take part "MESSAGE"')
        self.assertIn(
            "jig take part MESSAGE", self.sh(self.part, "git", "commit", "-qam", "Make x two", ok=True).stderr
        )
        self.refuses("take", "part", says="say what it does")
        self.refuses("take", "part", "by a robot", says="no robot")
        self.lets("take", "part", "Make x two", "--dry-run", says="it could be taken in")
        self.assertTrue(self.part.exists())
        self.lets("take", "part", "Make x two", says="its worktree and its branch are gone")
        self.assertEqual((self.base / "app/sub.py").read_text(), "x = 2\n")
        self.assertFalse(self.part.exists())
        self.assertEqual(self.sh(self.clone, "git", "branch", "--list", "part"), "")
        self.refuses("take", "part", says="comes back to no other branch")
        self.lets("next", "base", says="round 1 of 2")

    def test_what_is_refused_leaves_all_as_it_is(self):
        self.write(self.part, {"app/sub.py": "x = 2\n", "docs/a.md": "x\n"})
        self.refuses("take", "part", "Make x two", says="nobody said it would: docs/a.md")
        self.refuses("step", self.part, says="NEXT: it changes what this job does not name: docs/a.md")
        self.sh(self.part, "git", "checkout", "docs/a.md")
        self.write(self.part, {"app/sub.py": "bad\n"})
        self.refuses("take", "part", "Make x two", says="no-bad fails")
        self.write(self.part, {"app/sub.py": "x = 2\n"})
        self.write(self.base, {"app/add.py": "half\n"})
        self.refuses("take", "part", "Make x two", says="base is not committed")
        self.lets("step", self.part)
        self.commit(self.base, files={"app/sub.py": "x = 3\n"})
        self.refuses("take", "part", "Make x two", says="it conflicts with base in app/sub.py")
        self.assertEqual((self.part / "app/sub.py").read_text(), "x = 2\n")
        self.assertTrue(self.trees.joinpath("part").exists())
        self.sh(self.base, "git", "diff", "--exit-code", "HEAD")
        self.refuses("take", "base", "x y", says="comes back to no other branch")

    def test_it_can_stop_after_every_step(self):
        self.write(self.part, {"app/sub.py": "x = 2\n"})
        real = Git.call
        for word in ("commit", "merge", "worktree", "branch"):

            def stopped(git, *args, word=word, **more):
                if args[0] == word and "list" not in args and "--show-current" not in args:
                    raise KeyboardInterrupt
                return real(git, *args, **more)

            with (
                unittest.mock.patch.object(Git, "call", stopped),
                self.assertRaises(KeyboardInterrupt),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                take.take(self.project(), "part", "Make x two")
        self.lets("take", "part", "Make x two", says="are gone")
        self.assertEqual((self.base / "app/sub.py").read_text(), "x = 2\n")

    def test_what_came_after_the_merge_is_not_lost(self):
        self.write(self.part, {"app/sub.py": "x = 2\n"})
        real = Git.call

        def stopped(git, *args, **more):
            if args[:2] == ("worktree", "remove"):
                raise KeyboardInterrupt
            return real(git, *args, **more)

        with (
            unittest.mock.patch.object(Git, "call", stopped),
            self.assertRaises(KeyboardInterrupt),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            take.take(self.project(), "part", "Make x two")
        self.write(self.part, {"app/sub.py": "x = 4\n"})
        self.refuses("take", "part", says="say what it does")
        self.lets("take", "part", "Make x four")
        self.assertEqual((self.base / "app/sub.py").read_text(), "x = 4\n")


class Kinds(World):
    settings = "evidence = []\n[[check]]\nname = 'never'\ncommand = 'false'\nkinds = ['performance']\n[[forbid]]\nfiles = ['web/**']\nkinds = ['refactoring']\nreason = 'not the web'\n[[forbid]]\npattern = 'VERSION'\nnot_kinds = ['release']\nreason = 'only a release raises it'\n"
    TEST = (
        "import unittest\nfrom app.add import add\n\n\nclass T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(1, 2), {})\n"
    )

    def claim(self, kind):
        self.lets("claim", "own", "--touches", "app", "tests", "web", "--kind", kind)

    def test_a_setting_for_one_kind(self):
        t = self.tree("own", {"web/a.js": "x\n"})
        self.lets("check", t)
        self.claim("performance")
        self.refuses("check", t, says="never fails")
        self.claim("refactoring")
        self.refuses("check", t, says="not the web")
        self.assertRaisesRegex(
            Refused,
            r"check\[1\].kinds",
            settings.parse_project,
            "[[check]]\nname = 'a'\ncommand = 'b'\nkinds = ['magic']",
        )

    def test_a_setting_for_every_kind_but_one(self):
        t = self.tree("own", {"web/b.js": "VERSION = 2\n"})
        self.refuses("check", t, says="only a release raises it")
        self.claim("feature")
        self.refuses("check", t, says="only a release raises it")
        self.claim("release")
        self.lets("check", t)
        both = "[[check]]\nname = 'a'\ncommand = 'b'\nkinds = ['feature']\nnot_kinds = ['release']"
        self.assertRaisesRegex(Refused, "both `kinds` and `not_kinds`", settings.parse_project, both)

    def test_the_old_tests_stay(self):
        t = self.tree("own", {"tests/test_add.py": self.TEST.format(4)})
        self.claim("feature")
        self.lets("check", t)
        self.claim("refactoring")
        self.refuses("check", t, says="a person has to agree, in a terminal: jig agree old-tests")
        self.refuses("note", "old-tests", t, "it tested only the inside", says="only a person can agree")
        self.refuses("evidence", "old-tests", t, says="only a person can agree")
        self.lets(
            "next", "own", says=f"PERSON   own: only a person can agree to this\n         jig agree old-tests {t}"
        )
        self.lets("step", t, says="  - self.assertEqual(add(1, 2), 3)")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            evidence.agree(self.project(), t, "old-tests", ask=lambda _: "yes")
        self.assertIn("  - self.assertEqual(add(1, 2), 3)", out.getvalue())
        self.lets("check", t, says="a person agreed")

    def test_a_test_can_move(self):
        t = self.tree("own")
        self.claim("split-module")
        self.sh(t, "git", "mv", "tests/test_add.py", "tests/test_sum.py")
        self.write(t, {"tests/test_new.py": "x = 1\n"})
        self.commit(t)
        self.lets("check", t)

    def test_what_is_lost(self):
        self.assertEqual(
            kinds.lost({"tests/a": ["x", "x", ""], "src/a": ["y"]}, {"tests/b": ["  x"]}, ("tests/**",)),
            {"tests/a": ["x"]},
        )

    def test_a_mark_of_a_conflict(self):
        t = self.tree("own", {"app/add.py": "<<<<<<< HEAD\nx = 1\n=======\nx = 2\n>>>>>>> main\n"})
        self.refuses("check", t, says="app/add.py: a mark of a merge conflict is left")
        self.commit(t, files={"app/add.py": "x = 1\n=======\n"})
        self.lets("check", t)


if __name__ == "__main__":
    unittest.main()
