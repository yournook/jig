"""The steps of an agent: `jig step` names one thing after the other, and judges by what it runs itself."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from world import World

from jig import copies, settings, steps, ways

# Everything after the mark is a comment for the shell, so all tests run whichever files are given.
RUN = 'echo run >> "$JIG_STATE/runs"; python3 -m unittest -q #'
ADD = "import unittest\nfrom app.add import add\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(add(1, 2), 3)\n"
MORE = ADD + "\n    def test_more(self):\n        self.assertEqual({}, {})\n"
TEST = "tests/test_add.py"


class Steps(World):
    settings = f"evidence = []\n[work]\nmin_free_gb = 0\n[[check]]\nname = 'ok'\ncommand = 'true'\n[[forbid]]\npattern = 'TODO'\nreason = 'finish it'\n[test]\ncommand = '''{RUN}'''\nonly = ['**/*.py']\n"

    def begin(self, kind, *more, touches=("app", "tests", "docs")):
        """An agent of the lead with a job of this kind."""
        trees = self.top / "code" / "app.worktrees"
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", "base", str(trees / "base"), "origin/main")
        self.lets("claim", "base", "--touches", *touches, "--kind", kind)
        brief = self.top / "brief"
        brief.write_text("x")
        self.lets("work", "part", "--kind", kind, "--touches", *touches, "--brief", brief, "--onto", "base", *more)
        self.part = trees / "part"
        return self.part

    def next(self, says):
        return self.refuses("step", self.part, says=says)

    def done(self):
        return self.lets("step", self.part, says="DONE")

    def add_test(self, body, begin=ADD):
        self.write(self.part, {TEST: f"{begin}\n    def test_new(self):\n        {body}\n"})

    def runs(self):
        return len((self.project().state.folder / "runs").read_text().splitlines())

    def test_a_correction_needs_a_test_that_failed_before_it(self):
        self.begin("bug-fix")
        self.next("step 1 of 3: Find the cause in the code")
        self.add_test("self.assertEqual(add(1, 1), 2)")
        self.next("The changed tests pass with the code as it was")
        self.add_test("pass", begin="import app.nothing\n" + ADD)
        self.next("do not even start, so they show no fault: the output has `Failed to import test module`")
        self.add_test("self.assertEqual(add('1', 2), 3)")
        self.assertIn("TypeError", self.next("step 2 of 3: The test fails without a correction"))
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return a * int(b)\n"})
        self.assertIn("FAILED", self.next("Make this right in the code"))
        self.refuses("take", "part", "Take numbers as text", says="Make this right in the code")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return int(a) + int(b)\n"})
        self.done()
        # The proof is about these files, whoever asks and however often.
        runs = self.runs()
        self.done()
        self.lets("take", "part", "Take numbers as text", says="is in base")
        self.assertEqual(self.runs(), runs)

    def test_the_correction_can_come_first_and_the_worktree_stays_as_it_is(self):
        self.begin("bug-fix")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return int(a) + int(b)\n", "app/new.py": "y = 1\n"})
        self.next("step 1 of 3")
        self.add_test("self.assertEqual(add('1', 2), 3)")
        before = self.sh(self.part, "git", "status", "--porcelain")
        self.done()
        self.assertEqual(self.sh(self.part, "git", "status", "--porcelain"), before)
        self.assertEqual(list(Path(self.top).glob("**/jig-copy-*")), [])

    def test_a_test_that_only_fails_in_the_copy_proves_nothing(self):
        self.begin("bug-fix")
        self.add_test("open('ignored.txt').close(); self.assertEqual(add('1', 2), 3)")
        exclude = self.clone / ".git/info/exclude"
        exclude.write_text(exclude.read_text() + "\nignored.txt\n")
        self.write(self.part, {"ignored.txt": "x\n", "app/add.py": "def add(a, b):\n    return int(a) + int(b)\n"})
        self.assertIn("`share` in the section [test]", self.next("not in a new copy of the files"))
        with (self.clone / "jig.toml").open("a") as f:
            f.write("share = ['ignored.txt']\n")
        self.allow()
        self.done()

    def test_the_reason_why_no_test_shows_it_is_only_for_that_change(self):
        self.begin("bug-fix")
        base = self.part.parent / "base"
        self.lets("claim", "part", "--touches", "docs")
        self.commit(base, files={"docs/b.md": "x\n"})
        self.lets("note", "no-test", base, "only a word in a text")
        self.lets("work", "two", "--kind", "bug-fix", "--touches", "app", "--issue", 12, "--onto", "base")
        two = self.part.parent / "two"
        self.write(two, {"app/add.py": "def add(a, b):\n    return 0\n"})
        self.refuses("step", two, says="step 1 of 3")
        self.refuses("take", "two", "Add nothing", "--no-test", "just so", says="in at least four words")
        self.refuses("take", "two", "Add nothing", says="If no test can show it: jig take two MESSAGE --no-test WHY")
        # The tests that are there count all the same.
        self.refuses(
            "take", "two", "Add nothing", "--no-test", "it is only about speed", says="Make this right in the code"
        )
        self.write(two, {"app/add.py": "def add(a, b):\n    return b + a\n"})
        self.lets("take", "two", "Add the other way", "--no-test", "it is only about speed", says="is in base")
        self.assertIn("No test shows this: it is only about speed", self.sh(base, "git", "log", "-2", "--format=%B"))

    def test_a_document_needs_no_test_anywhere(self):
        self.lets("work", "own", "--kind", "bug-fix", "--touches", "docs", "--issue", 12)
        folder = self.top / "code" / "app.worktrees" / "own"
        self.commit(folder, files={"docs/a.md": "right\n"})
        self.lets("step", folder, says="DONE")
        self.lets("check", folder, says="ready")

    def test_a_file_that_a_test_reads_is_in_both_copies(self):
        self.begin("bug-fix")
        self.add_test("self.assertEqual(open('tests/testdata/in.txt').read(), 'x')")
        self.write(self.part, {"tests/testdata/in.txt": "x", "app/sub.py": "x = 2\n"})
        self.next("The changed tests pass with the code as it was")

    def test_what_is_deleted_is_tested_too(self):
        self.begin("refactoring")
        (self.part / "app/add.py").unlink()
        self.next("Make this right in the code")

    def test_a_new_test_file_that_only_the_code_names(self):
        self.begin("feature")
        # This project runs only the tests that its code lists, as Rust does.
        run = 'python3 -c \'import app.add as a, sys, unittest; n = getattr(a, "TESTS", []); n or print("no tests to run"); n and unittest.main(module=None, argv=["x", *n])\' #'
        text = (self.clone / "jig.toml").read_text()
        (self.clone / "jig.toml").write_text(text.replace(RUN, run))
        self.allow()
        self.add_test("from app.add import double; self.assertEqual(double(2), 4)")
        self.write(
            self.part, {"app/add.py": "def add(a, b):\n    return a + b\n\n\ndef double(a):\n    return 2 * a\n"}
        )
        self.next("step 2 of 4: None of the changed tests runs")
        with (self.part / "app/add.py").open("a") as f:
            f.write("\n\nTESTS = ['tests.test_add']\n")
        self.done()
        self.lets("claim", "part", "--touches", "app", "tests", "--kind", "bug-fix")
        self.next("none of the changed tests runs, probably because only your code names their file")

    def test_a_test_that_waits_forever_gets_words_of_its_own(self):
        self.begin("feature")
        with (self.clone / "jig.toml").open("a") as f:
            f.write("timeout = '2s'\n")
        self.allow()
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return a + b\n\n\nready = True\n"})
        self.add_test("import app.add, time; hasattr(app.add, 'ready') or time.sleep(9)")
        self.next("Give the test a short time limit of its own")

    def test_a_merge_that_is_not_committed(self):
        self.begin("merge-conflict", touches=("app", "tests"))
        base = self.part.parent / "base"
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return b + a\n"})
        self.sh(self.part, "git", "commit", "-qam", "mine", "--no-verify")
        self.commit(base, files={"app/add.py": "def add(a, b):\n    return a - -b\n", "docs/b.md": "of others\n"})
        self.assertIn("CONFLICT", self.sh(self.part, "sh", "-c", "git merge base || true"))
        self.next("Make this right in the code")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return b - -a\n"})
        self.sh(self.part, "git", "add", "-A")
        self.done()
        self.lets("take", "part", "Merge base", says="is in base")

    def test_work_that_nobody_described(self):
        folder = self.tree("own", {"app/add.py": "def add(a, b):\n    return 0\n"})
        self.assertIn("nobody said what kind of work this is", self.lets("step", folder, says="DONE"))

    def test_a_failure_is_not_remembered(self):
        self.begin("refactoring")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return b + a\n"})
        broken = self.project().state.folder / "broken"
        with (self.clone / "jig.toml").open("a") as f:
            f.write("timeout = '1m'\n")
        text = (self.clone / "jig.toml").read_text().replace("echo run", f"test ! -e {broken} || exit 1; echo run")
        (self.clone / "jig.toml").write_text(text)
        self.allow()
        broken.write_text("")
        self.next("step 1 of 2")
        broken.unlink()
        self.done()

    def test_a_feature_needs_tests_that_notice_it(self):
        self.begin("feature")
        self.next("step 1 of 4: Write the smallest code")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return a + b\n\n\ndef double(a):\n    return a\n"})
        self.next("step 1 of 4: Write a test")
        self.add_test("self.assertEqual(add(2, 2), 4)")
        self.next("step 3 of 4: The changed tests pass without your code too")
        self.add_test("from app.add import double; self.assertEqual(double(2), 4)")
        self.next("step 2 of 4: Make this right in the code")
        self.write(
            self.part, {"app/add.py": "def add(a, b):\n    return a + b\n\n\ndef double(a):\n    return 2 * a\n"}
        )
        # The old code cannot even start this test, which is right for something new.
        self.done()

    def test_a_change_without_code_needs_no_test(self):
        self.begin("feature")
        self.next("Write the smallest code")
        self.write(self.part, {"docs/a.md": "how\n"})
        self.done()

    def test_a_refactoring_keeps_the_old_tests_and_they_pass(self):
        self.begin("refactoring")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return b - a\n"})
        self.next("step 1 of 2: Make this right in the code")
        # A test can be about the inside. So its agent can go on, and a person has to agree before the pull request.
        self.add_test("pass", begin="import unittest\n\n\nclass T(unittest.TestCase):")
        self.assertIn("  - self.assertEqual(add(1, 2), 3)", self.done())

    def test_what_is_removed_is_in_no_file_anymore(self):
        self.refuses(
            "work", "x", "--kind", "remove-feature", "--touches", "app", "--issue", 12, says="with --gone NAME"
        )
        self.refuses(
            "work",
            "x",
            "--kind",
            "feature",
            "--gone",
            "a",
            "--touches",
            "app",
            "--issue",
            12,
            says="is for the kind remove-feature",
        )
        self.move_main(
            {"app/sub.py": "sub_all = 1\n", "docs/a.md": "Call sub_all.\n", "app/deep/one.py": "sub_all_of_it = 1\n"}
        )
        self.sh(self.clone, "git", "fetch", "-q")
        self.begin("remove-feature", "--gone", "sub_all", "sub-all")
        self.write(self.part, {"app/sub.py": "", "app/more.py": "sub_all = 2\n", "app/sub_all.py": ""})
        said = self.next("step 1 of 3: Take these out too")
        self.assertIn("app/sub_all.py: the name of the file", said)
        self.assertIn("docs/a.md:1:Call sub_all.", said)
        self.assertIn("app/more.py:1:", said)
        self.assertNotIn("one.py", said)
        self.write(self.part, {"docs/a.md": "Nothing.\n", "app/more.py": "z = 2\n"})
        (self.part / "app/sub_all.py").unlink()
        self.done()

    def test_a_test_that_fails_now_and_then_has_to_pass_several_times(self):
        self.begin("flaky-test")
        count = self.top / "count"
        count.write_text("")
        # It fails the second time.
        self.add_test(f"f = open({str(count)!r}, 'a+'); f.write('x'); f.seek(0); self.assertNotEqual(f.read(), 'xx')")
        self.next("This was run 2 of 3")
        # The run that passed counts no more, so it is not done by calling again.
        count.write_text("")
        self.next("This was run 2 of 3")
        self.add_test("self.assertEqual(add(1, 1), 2)")
        self.done()

    def test_the_paths_of_others_and_the_checks_come_too(self):
        self.begin("missed-mutant", touches=("app/add.py", "tests"))
        self.next("step 1 of 3: Write a test")
        self.write(self.part, {"app/sub.py": "x = 2\n"})
        self.next("it changes what this job does not name: app/sub.py")
        self.sh(self.part, "git", "checkout", "app/sub.py")
        self.write(self.part, {TEST: MORE + "\n# TODO\n"})
        self.assertIn("NOT FINISHED: tests/test_add.py: finish it", self.next("NEXT, the last step: correct this"))
        self.write(self.part, {TEST: MORE})
        self.done()

    def test_a_task_of_nook_has_the_same_steps_and_can_write_no_records(self):
        self.lets("install")
        self.lets("start", 12, "--kind", "bug-fix", "--touches", "app", "tests")
        self.part = Path(self.now()["tasks"][0]["worktree"])
        os.environ["NOOK_TASK_ID"] = "1"
        records = self.project().state.folder / "records"
        records.mkdir(exist_ok=True)
        records.chmod(0o500)
        self.addCleanup(records.chmod, 0o700)
        self.refuses("take", "x", says="only step, ways, way, and queue are for you")
        self.next("step 1 of 3")
        self.add_test("self.assertEqual(add('1', 2), 3)")
        self.next("step 2 of 3")
        self.write(self.part, {"app/add.py": "def add(a, b):\n    return int(a) + int(b)\n"})
        self.done()

    def test_the_lead_cannot_open_a_pull_request_without_the_proof(self):
        self.lets("work", "own", "--kind", "bug-fix", "--touches", "app", "tests", "--issue", 12)
        folder = self.top / "code" / "app.worktrees" / "own"
        self.commit(folder, files={"app/add.py": "def add(a, b):\n    return int(a) + int(b)\n", TEST: MORE})
        self.refuses("check", folder, says="so they do not show the fault")
        # To claim it anew does not make it work of a person.
        self.lets("claim", "own", "--touches", "app", "tests")
        self.refuses("check", folder, says="so they do not show the fault")
        self.lets("note", "no-test", folder, "the fault is only in how it is typed")
        self.lets("check", folder, says="ready")


class WithoutTheCommand(World):
    settings = "evidence = []\n[work]\nmin_free_gb = 0\n[[check]]\nname = 'ok'\ncommand = 'true'\n"

    def test_only_what_needs_no_test_is_judged(self):
        project = self.project()
        self.assertEqual(steps.names(project, "bug-fix"), [])
        self.assertEqual(steps.names(project, "remove-feature"), ["gone"])
        self.assertEqual(steps.names(project, "investigation"), [])
        self.lets("work", "own", "--kind", "bug-fix", "--touches", "app", "--issue", 12, says="made")
        kickoff = next(project.state.folder.glob("kickoffs/*")).read_text()
        self.assertIn("# Bug fix", kickoff)
        folder = self.top / "code" / "app.worktrees" / "own"
        self.refuses("step", folder, says="Nothing is changed yet")
        self.write(folder, {"app/add.py": "x = 1\n"})
        self.lets("step", folder, says="DONE")


class Copies(World):
    def test_the_copy_has_the_old_code_the_new_tests_and_what_is_shared(self):
        t = self.tree("own", {"app/add.py": "new\n", "app/sub.py": "new\n"})
        self.write(t, {TEST: "new test\n", "tests/more/test_b.py": "b\n", "node_modules/m.js": "m\n"})
        (t / "tests/__init__.py").unlink()
        tests = [TEST, "tests/more/test_b.py", "tests/__init__.py"]
        # A project can leave its tests out of an archive.
        self.commit(t, files={".gitattributes": "tests export-ignore\n"})
        before = self.sh(t, "git", "status", "--porcelain")
        with copies.copy(self.project().at(t), tests, ("node_modules", "missing")) as folder:
            read = {str(f.relative_to(folder)): f.read_text() for f in folder.rglob("*") if f.is_file()}
            self.assertEqual(read["app/add.py"], "def add(a, b):\n    return a + b\n")
            self.assertEqual((read[TEST], read["tests/more/test_b.py"]), ("new test\n", "b\n"))
            self.assertNotIn("tests/__init__.py", read)
            self.assertEqual((folder / "node_modules/m.js").read_text(), "m\n")
            self.assertFalse((folder / ".git").exists())
            self.assertEqual(self.sh(t, "git", "status", "--porcelain"), before)
        self.assertFalse(folder.exists())
        self.assertEqual((t / "node_modules/m.js").read_text(), "m\n")

    def test_files_that_become_folders_and_links_back_into_the_project(self):
        t = self.tree("own", {"bin/tool/a": "a\n", "b": "b\n", "packages/core/i": "old\n"})
        self.sh(t, "git", "push", "-q", "--no-verify", "origin", "own:main")
        self.sh(t, "git", "fetch", "-q")
        (t / "bin/tool/a").unlink()
        (t / "bin/tool").rmdir()
        (t / "b").unlink()
        self.write(
            t,
            {
                "bin/tool": "file\n",
                "b/c": "c\n",
                "packages/core/i": "new\n",
                "node_modules/@x/y/i": "y\n",
                "node_modules/z/i": "z\n",
            },
        )
        (t / "node_modules/core").symlink_to("../packages/core")
        (t / "node_modules/@x/core").symlink_to("../../packages/core")
        (t / "link").symlink_to("nowhere")
        with copies.copy(
            self.project().at(t), ["bin/tool", "bin/tool/a", "b", "b/c", "link"], ("node_modules",)
        ) as folder:
            self.assertEqual((folder / "bin/tool").read_text() + (folder / "b/c").read_text(), "file\nc\n")
            self.assertEqual(os.readlink(folder / "link"), "nowhere")
            for name, text in (("core", "old\n"), ("@x/core", "old\n"), ("@x/y", "y\n"), ("z", "z\n")):
                self.assertEqual((folder / "node_modules" / name / "i").read_text(), text, name)

    def test_a_submodule_can_be_shared(self):
        t = self.tree("own", {})
        source, target = t / "vendor", t / "there"
        self.write(t, {"vendor/a": "a\n"})
        target.mkdir()
        copies._share(source, target, t, t / "copy")
        self.assertEqual((target / "a").read_text(), "a\n")

    def test_what_a_killed_jig_left_goes(self):
        child = subprocess.Popen(["true"])
        child.wait()
        dead, alive = (Path(tempfile.gettempdir()) / f"{copies.NAME}{n}-x" for n in (child.pid, os.getpid()))
        for folder in (dead, alive):
            folder.mkdir()
            self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        copies._sweep()
        self.assertEqual((dead.exists(), alive.exists()), (False, True))

    def test_the_usual_ways_to_say_that_a_test_did_not_start(self):
        test = settings.parse_project("[test]\ncommand = 'x'\n").test
        for text in (
            "error[E0425]: cannot find",
            "ImportError: Failed to import test module: a",
            "ERROR collecting a\n1 error during collection",
            "FAIL a [build failed]",
            "x.ts(1,1): error TS2305: no",
            "A.cs(1,2): error CS0103: no",
            "Compilation failed; see the compiler",
            "a/b.swift:1:2: error: cannot find 'x' in scope",
            "Error: Cannot find module './new'",
            "sh: jest: command not found",
            "sh: 1: jest: not found",
        ):
            self.assertTrue(test.not_built.search(text), text)
        for text in (
            "assertion failed: a == b",
            "AssertionError: 1 != 2",
            "--- FAIL: TestAdd",
            "SyntaxError: Unexpected end of JSON input",
            "ImportError: no plugin x",
        ):
            self.assertFalse(test.not_built.search(text), text)
        for text in (
            "Ran 0 tests in 0.000s\n\nNO TESTS RAN",
            "no tests ran in 0.01s",
            "No tests found, exiting",
            "error: no tests to run",
        ):
            self.assertTrue(test.no_tests.search(text), text)
        for text in ("Ran 10 tests in 1s", "?   a/b [no test files]\nok  a/c", "running 0 tests\n\nrunning 3 tests"):
            self.assertFalse(test.no_tests.search(text), text)

    def test_the_kinds_and_steps_fit_together(self):
        self.assertLessEqual(set(steps.STEPS), set(ways.names()))
        self.assertEqual({n for of in steps.STEPS.values() for n in of}, set(steps.JUDGES))


if __name__ == "__main__":
    unittest.main()
