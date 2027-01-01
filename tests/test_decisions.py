"""The decisions that need no Git, no GitHub, and no nook."""

import re
import unittest

from world import ROOT

from jig import cli, git, github, lead, overlap, patterns, rules, settings, ship, watch, ways
from jig.run import Refused


class Settings(unittest.TestCase):
    def refused(self, text, *says):
        with self.assertRaises(Refused) as e:
            settings.parse_project(text)
        for s in says:
            self.assertIn(s, str(e.exception))

    def test_an_unknown_key_is_named(self):
        self.refused("bases = 'x'", "jig.toml", "`bases`")
        self.refused("[work]\nmax_task = 1", "`work.max_task`", "max_tasks")
        self.refused("[[check]]\nname = 'a'\ncommand = 'b'\n[[check]]\nname = 'c'\nrun = 'd'", "`check[2].run`")
        with self.assertRaisesRegex(Refused, "`agent.modle`"):
            settings.parse_person("[agent]\nmodle = 'x'")

    def test_a_wrong_value_is_named(self):
        self.refused("[work]\nmax_tasks = '3'", "`work.max_tasks`", "a whole number")
        self.refused("[work]\nmax_tasks = true", "`work.max_tasks`")
        self.refused("[work]\nmax_tasks = 0", "too small")
        self.refused("tests = 'a'", "a list of texts")
        self.refused("[check]\nname = 'a'", "[[ ]]")
        self.refused("[[check]]\nname = 'a'\ncommand = 'b'\ntimeout = 'soon'", "`check[1].timeout`")
        self.refused("[[check]]\nname = 'a'", "`check[1].command`")
        self.refused("[[check]]\nname = 'a b'\ncommand = 'c'", "`check[1].name`")
        self.refused("[[check]]\nname = 'a'\ncommand = 'c'\n[[check]]\nname = 'a'\ncommand = 'c'", "two entries")
        self.refused("[[evidence]]\nname = 'a'", "belongs_to")
        self.refused("[[evidence]]\nname = 'a'\nbelongs_to = 'tree'", "commit, patch")
        self.refused("[[evidence]]\nname = 'no-test'\nbelongs_to = 'patch'", "uses no-test itself")
        self.refused("[[forbid]]\nreason = 'x'", "either `pattern` or `files`")
        self.refused("[[forbid]]\npattern = 'x'", "reason")
        self.refused("[[forbid]]\npattern = '('\nreason = 'x'", "regular expression")
        self.refused("[[forbid]]\nfiles = ['x']\nreason = 'x'\nin = ['commit']", "leave out `in`")
        self.refused("[pull_request]\nconflicts = 'some'", "mine, all, none")
        self.refused("[pull_request]\nauto_merge = 'yes'", "true or false or a list of texts")
        self.refused("x =", "no valid TOML")

    def test_the_defaults(self):
        s = settings.parse_project("")
        self.assertEqual((s.auto_merge, [e.name for e in s.evidence], s.checks), (False, ["review"], ()))
        self.assertEqual(settings.parse_project("evidence = []").evidence, ())

    def test_the_gates_are_the_checks_unless_there_are_others(self):
        nook = "[[gate]]\nname='a'\ncommand='x'\ntimeout='2m'\n[[gate]]\nname='b'\ncommand='y $NOOK_DIFF'"
        s = settings.parse_project("", nook)
        self.assertEqual(
            ([(c.name, c.command, c.seconds) for c in s.checks], s.left_to_nook), ([("a", "x", 120)], ("b",))
        )
        s = settings.parse_project("[[check]]\nname='c'\ncommand='z'", nook)
        self.assertEqual(([c.name for c in s.checks], s.left_to_nook), (["c"], ()))
        self.assertEqual(settings.parse_project("check = []", nook).checks, ())

    def test_what_init_writes_is_valid_and_every_key_is_in_it(self):
        text = ways.text("templates", "jig.toml").replace("{base}", '"main"').replace("{name}", "app")
        self.assertEqual(settings.parse_project(text).base, "main")
        self.assertEqual(settings.parse_person(ways.text("templates", "config.toml")), settings.Person())
        # With its examples turned on, too. Lines of prose have no `=` after their first word.
        on = re.sub(r"^# (?=\[|\w+ = )", "", text, flags=re.M)
        found = settings.parse_project(on)
        self.assertEqual(found.tools, ("Bash(make *)",))
        self.assertEqual(len(found.forbid), 2)
        self.assertEqual(
            (found.test.command, found.test.seconds, found.test.share), ("pytest -q", 1800, ("node_modules",))
        )
        for table in (
            settings.PROJECT,
            settings.PROJECT["work"],
            settings.PROJECT["agent"],
            settings.PROJECT["pull_request"],
            settings.PROJECT["test"],
        ):
            for key in table:
                self.assertRegex(text, rf"(?m)^(# )?\[*{key}\b", key)
        settings.parse_person(re.sub(r"^# (?=\[\[|\w+ = )", "", ways.text("templates", "config.toml"), flags=re.M))


class Patterns(unittest.TestCase):
    def test_they_mean_what_they_mean_in_nook(self):
        for path, pattern, fits in [
            ("a/b/c.py", "a", True),
            ("a/b/c.py", "a/", True),
            ("ab/c.py", "a", False),
            ("a/b/c.py", "a/*", False),
            ("a/b.py", "a/*", True),
            ("a/b/c.py", "a/**", True),
            ("a/b/c.py", "**/*.py", True),
            ("c.py", "**/*.py", True),
            ("a/tests/x", "**/tests/**", True),
            ("tests/x", "**/tests/**", True),
            ("a/[id]/x", "a/[id]", True),
            ("test_a.py", "**/test_?.py", True),
            ("a.pyc", "*.py", False),
        ]:
            self.assertEqual(patterns.matches(path, [pattern]), fits, (path, pattern))

    def test_two_paths_at_the_same_place(self):
        self.assertTrue(patterns.same_place("a/b", "a/b/c.rs") and patterns.same_place("a/b/", "a/b"))
        self.assertFalse(patterns.same_place("a/b", "a/bc"))
        self.assertEqual(patterns.shared(["x/y"], {"x/y/z", "x/q"}), ["x/y/z"])

    def test_the_usual_names_of_tests(self):
        for f in ("tests/a.py", "a/test_b.py", "a/b_test.go", "web/a.test.ts", "spec/a_spec.rb", "src/__tests__/a.js"):
            self.assertTrue(patterns.matches(f, settings.TESTS), f)
        for f in ("src/latest.py", "src/contest/a.py", "src/attest_a.py"):
            self.assertFalse(patterns.matches(f, settings.TESTS), f)


class Rules(unittest.TestCase):
    RULES = settings.parse_project("""
        [[forbid]]
        pattern = 'print\\('
        only = ["src/**"]
        reason = "use the logger"
        [[forbid]]
        files = ["VERSION"]
        reason = "only at a release"
        [[forbid]]
        files = ["ui/**"]
        reason = "add a picture"
        refuse = false
        [[forbid]]
        pattern = 'robot'
        in = ["commit", "pull_request"]
        reason = "no robot"
    """).forbid

    def test_a_change(self):
        def of(files, added=None):
            return rules.in_change(self.RULES, files, added or {})

        self.assertEqual(of(["src/a.py"], {"src/a.py": ["print(1)"]}), [("src/a.py: use the logger", True)])
        self.assertEqual(of(["b.py"], {"b.py": ["print(1)", "robot"]}), [])
        self.assertEqual(
            of(["VERSION", "ui/a"]), [("VERSION: only at a release", True), ("ui/a: add a picture", False)]
        )

    def test_a_forbidden_line_that_only_moved_is_not_new(self):
        def of(gone, *lines):
            return bool(rules.in_change(self.RULES, ["src/b.py"], {"src/b.py": list(lines)}, gone))

        old = {"src/a.py": ["    print(1)"]}
        self.assertFalse(of(old, "print(1)"))
        self.assertTrue(of(old, "print(1)", "print(1)"))
        self.assertTrue(of(old, "print(2)"))
        self.assertTrue(of({"docs/a.py": ["print(1)"]}, "print(1)"))

    def test_messages(self):
        self.assertEqual(
            rules.in_commits(self.RULES, [("abc", "x\n\na robot"), ("def", "print(")]),
            [("the message of commit abc: no robot", True)],
        )
        self.assertEqual(len(rules.in_pull_request(self.RULES, "robot", "")), 1)
        self.assertEqual(rules.in_pull_request(self.RULES, "a", "b"), [])

    def test_which_checks_a_change_needs(self):
        c = settings.Check("a", "b", only=("src/**",), if_added=re.compile("sleep"))
        self.assertTrue(rules.needs(c, {"src/a"}, {"src/a": ["sleep 1"]}))
        self.assertFalse(rules.needs(c, {"src/a", "b"}, {"src/a": ["x"], "b": ["sleep 1"]}))
        self.assertFalse(rules.needs(c, {"b"}, {"b": ["sleep"]}))
        self.assertTrue(rules.needs(settings.Check("a", "b"), {"b"}, {}))
        self.assertFalse(rules.needs(settings.Check("a", "b"), set(), {}))


class GitTexts(unittest.TestCase):
    def test_added_lines_do_not_mistake_text_for_names(self):
        patch = (
            "diff --git a/x y b/x y\n--- a/x y\t\n+++ b/x y\t\n@@ -1,2 +1,2 @@ f\n--- a/z\n-b\n+++ b/z\n+c\n"
            "\\ No newline at end of file\ndiff --git a/g b/g\n--- a/g\n+++ /dev/null\n@@ -1 +0,0 @@\n-g\n"
        )
        self.assertEqual(git.added_lines(patch), {"x y": ["++ b/z", "c"]})

    def test_addresses_of_remotes(self):
        for url in (
            "git@github.com:o/n.git",
            "https://github.com/o/n",
            "https://me@github.com/o/n.git/",
            "ssh://git@github.com:22/o/n.git",
            "github.com:o/n",
        ):
            self.assertEqual(github.parse_remote(url), ("github.com", "o", "n"), url)
        for url in ("/a/b.git", "https://example.com/a/b/c", "file:///a/b", "git@github.com:n", "https://h/../n"):
            self.assertIsNone(github.parse_remote(url), url)


class PullRequests(unittest.TestCase):
    DONE = {"name": "a", "status": "COMPLETED", "conclusion": "SUCCESS"}
    BAD = {"name": "b", "status": "COMPLETED", "conclusion": "FAILURE"}
    RUNS = {"name": "c (macos)", "status": "IN_PROGRESS"}

    def test_when_a_push_is_let_through(self):
        def why(*checks, ignore=(), state="OPEN", **more):
            return github.why_no_push({"state": state, "statusCheckRollup": list(checks), **more}, ignore)

        self.assertIn("not open", why(self.BAD, state="MERGED"))
        self.assertIn("still runs (c (macos))", why(self.BAD, self.RUNS))
        self.assertIn("has not failed", why(self.DONE))
        self.assertIn("has not failed", why(self.DONE, self.BAD, ignore=["b*"]))
        self.assertIsNone(why(self.DONE, self.BAD))
        self.assertIsNone(why(self.BAD, self.RUNS, ignore=["*macos*"]))
        self.assertIsNone(why(self.DONE, mergeable="CONFLICTING"))
        self.assertIsNone(why(self.DONE, reviewDecision="CHANGES_REQUESTED"))
        self.assertIsNone(why({"context": "x", "state": "ERROR"}))
        self.assertIn("still runs", why({"context": "x", "state": "PENDING"}))

    def test_the_hook(self):
        z, c = "0" * 40, "c" * 40

        def bad(line, known=()):
            return ship.refused_pushes([line], lambda commit, _: commit in known, ["try-*"])

        self.assertEqual(bad(f"HEAD {c} refs/heads/a/b {z}"), ["a/b"])
        self.assertEqual(bad(f"HEAD {c} refs/heads/a/b {z}", [c]), [])
        self.assertEqual(bad(f"HEAD {c} refs/heads/try-1 {z}"), [])
        self.assertEqual(bad(f"(delete) {z} refs/heads/a {c}"), [])
        self.assertEqual(bad(f"refs/tags/v1 {c} refs/tags/v1 {z}"), [])

    def test_who_merges(self):
        self.assertTrue(ship.merges_itself(True, None) and ship.merges_itself(("One",), "One"))
        self.assertFalse(
            ship.merges_itself(False, "One")
            or ship.merges_itself(("One",), "Two")
            or ship.merges_itself(("One",), None)
        )


class Overlaps(unittest.TestCase):
    def test_pairs(self):
        works = {
            "a": overlap.Work("a", {"x/y"}),
            "b": overlap.Work("b", {"x/y"}, "a"),
            "c": overlap.Work("c", {"x/y"}, "a"),
        }
        self.assertEqual(overlap.pairs(works), {("b", "c"): ["x/y"]})

    def test_against(self):
        works = {"a": overlap.Work("A", {"x/y"}), "b": overlap.Work("B", {"x/z"}, refuses=False)}
        self.assertEqual(overlap.against(["x"], works), [("A changes x/y too", True), ("B changes x/z too", False)])
        self.assertEqual(overlap.against(["x"], works, {"a", "b"}), [])

    def test_whose_pull_requests_count(self):
        p = {"author": {"login": "me"}}
        self.assertEqual(
            [overlap.counts(p, s, m) for s, m in (("all", None), ("mine", "me"), ("mine", "you"), ("none", "me"))],
            [True, True, False, False],
        )

    def test_paths(self):
        files = [f"src/a/{n}.py" for n in range(8)] + ["src/b/x.py", "docs/a.md", "docs/b.md", "README.md"]
        for path, wrong in [
            ("src", None),
            ("docs", None),
            ("src/b", None),
            ("src/b/new.py", None),
            ("new.py", None),
            ("src/c/new.py", "not in the repository"),
            ("/src", "no path"),
            ("..", "no path"),
            ("src/../x", "no path"),
            (".", "no path"),
            ("src/*", "a pattern"),
            ("lib/x", "not in the repository"),
        ]:
            found = overlap.check_paths([path], files)
            self.assertTrue(wrong in found if wrong else found is None, (path, found))
        self.assertIn("too wide", overlap.check_paths(["docs/"], files, ["docs"]))

    def test_how_wide_a_folder_may_be(self):
        files = [f"pack/src/{part}/{n}.py" for part in "ab" for n in range(20)] + [
            f"pack/pictures/{n}.png" for n in range(500)
        ]
        found = overlap.check_paths(["pack/src"], files)
        self.assertIn("it has 40 files", found)
        self.assertIn("pack/src/a (20), pack/src/b (20)", found)
        self.assertIn("too wide", overlap.check_paths(["pack"], files))
        # Below a folder without folders are only single files.
        for paths, more in (
            (["pack/src/a", "pack/src/b"], {}),
            (["pack/pictures"], {}),
            (["pack/src"], {"most": 40}),
            (["pack"], {"alone": True}),
        ):
            self.assertIsNone(overlap.check_paths(paths, files, **more), paths)

    def test_what_is_claimed_and_not_changed(self):
        claim = {"touches": ["a", "b c"]}
        self.assertTrue(overlap.unused(claim, "x", {"b c/d"}).endswith("jig claim x --touches 'b c'"))
        self.assertIsNone(overlap.unused(claim, "x", {"b c/d", "a/e"}))
        self.assertIsNone(overlap.unused({}, "x", {"a"}))

    def test_scopes(self):
        self.assertEqual(lead.scopes(["a/[id]/", "b"]), ["a/[[]id]", "b"])
        self.assertEqual(lead.scopes(["a", "b{"]), [])


class Goals(unittest.TestCase):
    BODY = f"Text\n- [ ] #{1} one\n  * [x] #{2}\n- [ ] #{1}0 ten\n- [ ] no number\n"

    def test_the_list(self):
        self.assertEqual(lead.items(self.BODY), [(1, False), (2, True), (10, False)])

    def test_a_tick_changes_one_line(self):
        new = lead.tick(self.BODY, 1)
        self.assertEqual(lead.items(new), [(1, True), (2, True), (10, False)])
        self.assertEqual(new.replace("[x]", "[ ]"), self.BODY.replace("[x]", "[ ]"))


class Watching(unittest.TestCase):
    def test_what_is_late(self):
        since = {"task 3 needs_review": 0, "task 4 running": 0, "PR 5 open": 0, "PR 5 failing: open": 0}
        self.assertEqual(watch.late(since, 45 * 60 + 1), {"task 3 needs_review"})
        self.assertEqual(watch.late(since, 45 * 60), set())
        self.assertEqual(watch.late(since, 120 * 60 + 1), {"task 3 needs_review", "PR 5 open"})

    def test_what_is_new(self):
        self.assertEqual(
            watch.news({"PR 5 open", "task 1 running"}, {"task 1 failed"}),
            ["task 1 failed", "PR 5 was merged or closed"],
        )

    def test_rounds(self):
        def of(sha, end, n=1):
            return {"head_sha": sha, "conclusion": end, "id": n}

        failed = {1: ["test (3, linux)", "test (4, linux)"], 2: ["macos"]}.__getitem__
        runs = [of("a", "failure"), of("a", "success"), of("b", "cancelled"), of("c", "failure", 2), of("d", "success")]
        n, why = watch.rounds(runs, failed, ["macos"])
        self.assertEqual(
            (n, dict(why)), (4, {"test": 1, "replaced by a push": 1, "only jobs that do not count": 1, "passed": 1})
        )


class Texts(unittest.TestCase):
    def test_every_way_has_its_parts(self):
        self.assertGreaterEqual(len(ways.names()), 19)
        for n in ways.names():
            text = ways.way(n)
            self.assertRegex(text, r"\A# .+\nWhen: .+\n\n## Steps\n(.+\n)?1\. ", n)
            for part in ("## Done when\n- ", "## Usual mistakes\n- "):
                self.assertIn(part, text, n)
            self.assertIn(n, ways.listing())
        self.assertRaises(Refused, ways.way, "../SKILL")

    def test_the_texts_name_only_what_is_there(self):
        commands = {a.dest: a for a in cli.parser()._actions}["do"].choices
        for file in [
            *ROOT.glob("*.md"),
            *(ROOT / "ways").glob("*"),
            *(ROOT / "playbooks").glob("*"),
            *(ROOT / "agent").glob("*"),
        ]:
            text = file.read_text()
            shell = "\n".join(re.findall(r"^```sh\n(.*?)^```", text, re.M | re.S))
            for name in re.findall(r"`jig ([a-z-]+)", text) + re.findall(r"^jig ([a-z]+)", shell, re.M):
                self.assertIn(name, commands, file)
            for name in re.findall(r"jig way ([a-z-]+)", text):
                self.assertIn(name, ways.names(), file)
            for name in re.findall(r"`(?:playbooks/)?([a-z-]+)\.md`", text):
                self.assertTrue(
                    (ROOT / "playbooks" / f"{name}.md").exists() or (ROOT / "agent" / f"{name}.md").exists(),
                    (file, name),
                )

    def test_the_guide_has_every_playbook_once(self):
        guide = ways.guide(settings.Person())
        self.assertNotIn("description:", guide)
        for f in (ROOT / "playbooks").glob("*.md"):
            self.assertEqual(guide.count(f.read_text().splitlines()[0] + "\n"), 1, f)


if __name__ == "__main__":
    unittest.main()
