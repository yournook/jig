"""The example for the development of nook: everything in it is valid, and refuses what it should."""

import importlib.util
import json
import os
import shutil
import tomllib
import unittest

from world import ROOT, World

from jig import install, patterns, rules, settings, ship

EXAMPLE = ROOT / "examples" / "nook"


def load(name):
    spec = importlib.util.spec_from_file_location(name, EXAMPLE / "jig" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cloud = load("cloud")
NOOK = settings.parse_project((EXAMPLE / "jig.toml").read_text())
PERSON = settings.parse_person((EXAMPLE.parent / "person" / "config.toml").read_text())
ALL = NOOK.forbid + PERSON.forbid
OK = "clippy ended with 0\ntests ended with 0\n== end"


class Decisions(unittest.TestCase):
    def test_what_a_commit_may_not_have(self):
        def bad(text):
            return rules.in_commits(ALL, [("abc", text)])

        self.assertTrue(
            bad("x\n\nCo-Authored-By: Claude Opus <a@b>") and bad("Closes #" + "7") and bad("x\nClaude-Session: y")
        )
        self.assertEqual(bad("Fix the test of #" + "7"), [])
        self.assertEqual(bad("Say who is in Co-Authored-By: Claude"), [])

    def test_what_a_pull_request_may_not_have(self):
        def bad(text):
            return rules.in_pull_request(ALL, "", text)

        self.assertTrue(
            bad("Generated with [Claude Code](x)") and bad("\u65e5\u672c\u8a9e") and bad("\u3042") and bad("\u30a2")
        )
        self.assertEqual(bad("Closes #" + "7. It works."), [])

    def test_what_a_change_may_not_have(self):
        def bad(file, line=""):
            return [text for text, refuses in rules.in_change(ALL, [file], {file: [line]}) if refuses]

        for file, line in (
            ("CHANGELOG.md", ""),
            ("crates/a.rs", " if true || x"),
            ("crates/a.rs", "false && x"),
            ("crates/a.rs", "pub const PROTOCOL_VERSION: u32 = 80;"),
            ("a.rs", "const VERSION: u32 = 2;"),
        ):
            self.assertEqual(len(bad(file, line)), 1, (file, line))
        self.assertEqual(bad("crates/a.rs", "x"), [])
        self.assertEqual(bad("docs/a.md", "true || x"), [])

    def test_which_evidence_a_change_needs(self):
        def needed(file):
            return [e.name for e in NOOK.evidence if rules.needs(e, {file}, {})]

        self.assertEqual(needed("crates/a/src/b.rs"), ["review", "mutants", "tests"])
        self.assertEqual(needed("crates/nook-tui/tests/golden/a.txt"), ["screens", "review", "tests"])
        self.assertEqual(needed("docs/a.md"), ["review", "tests"])

    def test_which_checks_a_change_needs(self):
        def needed(file, line):
            return [c.name for c in NOOK.checks if rules.needs(c, {file}, {file: [line]})]

        self.assertEqual(needed("a.rs", "sleep 1"), ["fmt", "clippy", "waits"])
        self.assertEqual(needed("a.rs", "    #[test]"), ["fmt", "clippy", "new-tests"])
        self.assertEqual(needed("Cargo.toml", "sleep"), ["fmt", "clippy"])
        self.assertEqual(needed("a.md", "sleep"), [])

    def test_who_merges(self):
        self.assertTrue(ship.merges_itself(NOOK.auto_merge, NOOK.auto_merge[0]))
        self.assertFalse(ship.merges_itself(NOOK.auto_merge, "Another one"))
        self.assertTrue(patterns.name_matches("try-1", NOOK.free_branches))

    def test_the_last_message_of_a_session(self):
        self.assertIsNone(cloud.suite(OK))
        for text in (
            "tests ended with 100\n== end",
            "== end",
            "tests ended with 0",
            "clippy ended with 1\ntests ended with 0\n== end",
        ):
            self.assertTrue(cloud.suite(text), text)

    def test_only_new_lines_in_tests(self):
        add = "2\t0\tcrates/a/src/b/tests.rs\n"
        self.assertTrue(cloud.only_adds_tests(add, "+    assert!(x);"))
        for numstat, patch in (
            (add, "+#[ignore]"),
            ("1\t1\tcrates/a/src/b/tests.rs", "+x"),
            ("1\t0\tcrates/a/src/rust_tests.rs", "+x"),
        ):
            self.assertFalse(cloud.only_adds_tests(numstat, patch))


class InARepository(World):
    def setUp(self):
        super().setUp()
        shutil.copy(EXAMPLE / "jig.toml", self.clone)
        shutil.copytree(EXAMPLE / "jig", self.clone / ".jig")
        shutil.copytree(EXAMPLE.parent / "person", self.home / ".config" / "jig")
        self.allow()

    def test_the_agent_is_the_one_of_today(self):
        nook = (self.clone / "nook.toml").read_text().replace('"Read,Bash"', '"Read,Glob,Grep,Edit,Write,Bash"')
        (self.clone / "nook.toml").write_text(nook)
        self.allow()
        self.lets("install")
        agent = tomllib.loads((self.home / ".nook/nook.toml").read_text())["agent"][-1]
        self.assertEqual((agent["name"], agent["kind"], agent["timeout"]), ("jig", "claude-code", "2h"))
        self.assertEqual(agent["command"], str(self.home / "bin/claude-work"))
        self.assertIn("Read,Glob,Grep,Edit,Write,Bash,Skill,Agent", agent["args"])
        for tool in (*NOOK.tools, PERSON.model, "{prompt}", f"Bash({install.ways.PROGRAM} step)"):
            self.assertIn(tool, agent["args"])
        self.assertIn("CONTRIBUTING.md", agent["prompt"])
        self.assertIn("A result can be trusted", agent["prompt"])
        self.assertIn("Nothing of the user is lost or gets out", agent["prompt"])

    def test_the_tests_that_belong_to_a_file(self):
        about = load("test").about
        for file, one, says in (
            ("crates/a/src/run/check.rs", True, ("a", "(package(a) & not kind(test) & test(/^run::check(::|$)/))")),
            (
                "crates/a/src/run/check/tests.rs",
                True,
                ("a", "(package(a) & not kind(test) & test(/^run::check::tests(::|$)/))"),
            ),
            ("crates/a/src/run/mod.rs", True, ("a", "(package(a) & not kind(test) & test(/^run(::|$)/))")),
            ("crates/a/src/lib.rs", True, ("a", "package(a)")),
            ("crates/a/tests/push.rs", True, ("a", "(package(a) & kind(test) & test(/^push(::|$)/))")),
            ("crates/a/tests/push.rs", False, ("a", "(package(a) & binary(push))")),
            ("crates/a/tests/common/mod.rs", True, ("a", "package(a)")),
            ("crates/a/build.rs", True, None),
            ("docs/a.md", True, None),
        ):
            self.assertEqual(about(file, lambda _, one=one: one), says, file)

        above = load("test").above
        self.assertEqual(above("crates/a/src/run/check.rs"), "crates/a/src/run.rs")
        self.assertEqual(above("crates/a/src/run.rs"), "crates/a/src/lib.rs")

    def test_evidence_from_the_cloud(self):
        t = self.tree("own", {"crates/a/src/b.rs": "x\n"})
        self.write(t, {})
        commit = self.sh(t, "git", "rev-parse", "HEAD")
        state = self.home / ".local/state/jig/github.com/acme/app/cloud"
        state.mkdir(parents=True)
        a, b = self.top / "a", self.top / "b"
        a.write_text(OK)
        b.write_text(OK)
        self.refuses("evidence", "tests", t, "--", a, says="no cloud session was started")
        started = state / f"{commit}.tests-started"
        started.write_text(json.dumps({"of": 2}))
        self.refuses("evidence", "tests", t, "--", a, says="2 sessions were started, and 1 messages given")
        self.refuses("evidence", "tests", t, "--", a, b, says="two of the messages are the same")
        started.write_text(json.dumps({"of": 1}))
        b.write_text("tests ended with 1\n== end")
        self.refuses("evidence", "tests", t, "--", b, says="tests ended with 1")
        self.lets("evidence", "tests", t, "--", a, says="all pass on Linux")
        self.commit(t, files={"crates/a/src/b/tests.rs": "assert\n"})
        self.refuses("evidence", "tests", t, "--", a, says="give them as --tests")
        cargo = self.top / "bin" / "cargo"
        for code, does, says in ((1, self.refuses, "the new tests fail"), (0, self.lets, "and test(/a/) here")):
            cargo.write_text(f"#!/bin/sh\nexit {code}\n")
            cargo.chmod(0o755)
            does("evidence", "tests", t, "--", a, "--tests", "test(/a/)", says=says)
        self.commit(t, files={"crates/a/src/b.rs": "y\n"})
        self.refuses("evidence", "tests", t, "--", a, says="all of it has to run again")

    def test_evidence_of_mutants(self):
        t = self.tree("own", {"crates/a/src/b.rs": "x\n", "scripts/mutants.py": "#!/bin/sh\n"})
        for code, does, says in ((1, self.refuses, "Missed abc"), (0, self.lets, "Missed abc")):
            self.commit(t, files={"scripts/mutants.py": f"#!/bin/sh\necho Missed abc\nexit {code}\n"})
            os.chmod(t / "scripts/mutants.py", 0o755)
            self.sh(t, "git", "commit", "-q", "--no-verify", "--amend", "--no-edit", "-a", ok=True)
            does("evidence", "mutants", t, says=says)

    def test_starting_and_cleaning(self):
        # The program that opens a session is replaced, so that nothing leaves this machine.
        fake = self.clone / ".jig" / "cloud-start.py"
        fake.write_text("print('session_abc123')\n")
        t = self.tree("own", {"crates/a/src/b.rs": "x\n"})
        os.environ["JIG_STATE"] = str(self.top / "state")
        script = ("python3", str(self.clone / ".jig" / "cloud.py"))
        self.assertIn("session_abc123", self.sh(t, *script, "start", str(t), "12", "1"))
        prompt = next((self.top / "state/cloud").glob("*.txt")).read_text()
        self.assertIn("cloud-run.sh try-12-tests-", prompt)
        self.assertIn(" 0/1 main", prompt)
        self.assertIn("cargo nextest run", prompt)
        self.assertIn("the 1 cloud sessions", said := self.sh(t, *script, "clean", "12"))
        self.assertIn("1 try branches deleted", said)
        self.move_main({"web/a.js": "z\n"})
        self.assertIn("merge main first", self.sh(t, *script, "start", str(t), "12", ok=True).stderr)


if __name__ == "__main__":
    unittest.main()
