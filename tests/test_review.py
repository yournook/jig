"""The rounds of a review, the goals of a project, and the rules without effect."""

import contextlib
import re
import subprocess
import sys
import time
import unittest
import unittest.mock
from pathlib import Path

from terminal import Terminal
from world import ROOT, World

from jig import choose, effects, review, settings, ways
from jig.run import Refused

REAL = ("real: It loses the last line", "shown by: a file without a new line at its end")
NOT = ("not real: It is slow", "because: app/add.py:1 runs once")
LATER = ("later: The help is old", "written in: #" + "12")
ASK = ("ask: Two at once lose a record", "could do: the second one writes over the first")


class Form(unittest.TestCase):
    TOP = "looked at: the whole diff, by a fresh agent\n"

    def test_what_it_reads(self):
        looked, found = review.parse(
            self.TOP + "\nReal: A\n  title\nShown by: the test that\n\tfails without it\n" + "\n".join(NOT)
        )
        self.assertEqual(looked, "the whole diff, by a fresh agent")
        self.assertEqual(found[0], {"answer": "real", "title": "A title", "why": "the test that fails without it"})
        self.assertEqual(found[1]["answer"], "not real")

    def test_what_it_refuses(self):
        for text, says in (
            ("real: A\nshown by: input 0 divides", "has to say what was reviewed"),
            (self.TOP + "finding: A", "A: it has no answer: real, not real, later, ask"),
            (self.TOP + "real: A", "how to see it"),
            (self.TOP + "real: A\nshown by: yes", "how to see it"),
            (self.TOP + "real: A\nbecause: a.py:1", "does not follow a finding of its kind"),
            (self.TOP + "not real: A\nbecause: I looked at it", "FILE:LINE"),
            (self.TOP + "later: A\nwritten in: my head", "where it was written down"),
            (self.TOP + "ask: A\ncould do: harm", "what could happen"),
            (self.TOP + "- real: A\nshown by: input 0 divides", "line 2 is none of"),
            (self.TOP + "Real - A", "line 2 is none of"),
            (self.TOP + "\n".join([*REAL, *REAL]), "needs a title of its own"),
            (self.TOP + "corrected: A", "the test that fails without the correction"),
        ):
            with self.assertRaises(Refused, msg=text) as found:
                review.parse(text)
            self.assertIn(says, str(found.exception), text)


class Rounds(World):
    settings = "check = []\n[pull_request]\nauto_merge = true\n"

    def setUp(self):
        super().setUp()
        self.t = self.tree("own", {"app/add.py": "x = 1\n"})

    def answer(self, *said, at="own", fails=None):
        """What a person sees who decides about this worktree, or without one about what waits."""
        with self.person(*said) as out, self.assertRaisesRegex(Refused, fails) if fails else contextlib.nullcontext():
            review.decide(self.project(), self.t if at else None)
        return out.getvalue()

    def test_two_rounds_and_then_a_person(self):
        t = self.t
        self.refuses("check", t, says="jig review DIR FILE, round 1 of 2")
        self.assertIn("round 1 of 2: 1 real, 1 not real", self.reviewed(t, *REAL, *NOT, says="Correct what is real"))
        self.refuses("check", t, says="found something real: correct it first")
        self.commit(t, files={"app/add.py": "x = 2\n"})
        self.refuses("check", t, says="round 2 of 2")
        self.reviewed(t, *REAL, says="there is no other one")
        self.commit(t, files={"app/add.py": "x = 3\n"})
        self.refuses("review", t, self.findings(), says="nothing says that it is corrected")
        self.refuses("review", t, self.findings(), says="make it simpler, or cut it")
        self.refuses("check", t, says="ask them to run: jig decide")
        # Nothing goes on without an answer of the person.
        for said in (("",), (None,), ("Change nothing",), ("Decide with", "fine", "Change nothing")):
            self.assertRaisesRegex(Refused, "nothing was changed", self.answer, *said)
        self.refuses("check", t, says="no other one")
        self.answer("One more round")
        self.reviewed(t, *REAL, says="round 3 of 3")
        self.commit(t, files={"app/add.py": "x = 4\n"})
        self.refuses("review", t, self.findings(), says="it had 3 rounds")
        self.answer("Decide with", "読んだ", "Good enough")
        self.lets("check", t, says="a person decided: 読んだ")
        # That holds for this change and not for the next one.
        self.commit(t, files={"app/add.py": "x = 5\n"})
        self.refuses("check", t, says="no other one")

    def two_rounds(self, *last):
        self.reviewed(self.t, says="round 1 of 2")
        self.commit(self.t, files={"app/add.py": "x = 2\n"})
        self.reviewed(self.t, *last, says="round 2 of 2")

    def test_a_small_correction_after_the_last_round(self):
        t, title = self.t, "corrected: It loses the last line"
        self.refuses("review", t, self.findings(title, "tested by: test_last"), says="only for after the last round")
        self.two_rounds(*REAL)
        self.refuses(
            "review", t, self.findings(*REAL, title, "tested by: test_last"), says="only for after the last round"
        )
        self.commit(
            t,
            files={
                "app/add.py": "x = 3\n",
                "tests/test_last.py": "def test_last(): pass\n" + "#\n" * 200,
                "app/deep/one.py": "a_name = 1\n",
            },
        )
        for by in ("test_gone", "tests/test_add.py test_last", "def", "import", "python3", "README.md app"):
            self.refuses(
                "review",
                t,
                self.findings(title, "tested by: " + by),
                says="has the test " + by if len(by) > 4 else "comes `tested by:`",
            )
        self.assertRaisesRegex(
            Refused, "correction_lines` is too small", settings.parse_project, "[pull_request]\ncorrection_lines = -1"
        )
        self.refuses("review", t, self.findings(title, "tested by: test_last", *NOT), says="It is slow: only")
        self.refuses(
            "review",
            t,
            self.findings("corrected: Another", "tested by: test_last"),
            says="nothing says that it is corrected",
        )
        # Somebody noticed one more. It has to be corrected too.
        more = ("real: It is upside down", "shown by: any input with two lines")
        self.refuses(
            "review", t, self.findings(title, "tested by: test_last", *more), says="It is upside down: it is real"
        )
        self.refuses("check", t, says="no review")
        self.lets(
            "review",
            t,
            self.findings(
                title,
                "tested by: `tests/test_last.py test_last`",
                *more,
                "corrected: It is upside down",
                "tested by: a::b::test_last",
                *ASK,
            ),
            says="after round 2, corrected: It loses the last line, It is upside down",
        )
        self.assertIn("FOR THE PERSON", self.lets("check", t, says="ready"))
        self.lets("goal")
        # What is closed stays closed, and the base makes nothing new of it.
        self.move_main({"app/add.py": "import os\n" * 9 + (self.clone / "app/add.py").read_text()})
        self.sh(t, "git", "fetch", "-q", "origin")
        self.sh(t, "git", "merge", "-q", "-m", "m", "-X", "ours", "origin/main")
        self.refuses("check", t, says="which is no new round")
        self.lets("review", t, self.findings(), says="corrected: nothing new")
        # The next change needs a reason of its own.
        self.commit(t, files={"app/add.py": "x = 4\n"})
        self.refuses("check", t, says="no other one")
        self.refuses("review", t, self.findings(), says="nothing says what was corrected")
        self.refuses("review", t, self.findings(title, "tested by: test_last"), says="GitHub knows of no failed run")

    def test_a_large_correction_does_not_go_on(self):
        t, closed = self.t, ("corrected: It loses the last line", "tested by: test_last")
        self.two_rounds(*REAL)
        test = {"tests/test_last.py": "def test_last(): pass\n"}
        self.commit(t, files={"app/deep/one.py": "a = 1\n" * 99, **test})
        # 99 lines came and one went. A merge of the base adds nothing.
        self.move_main({"web/a.js": "z\n" * 300})
        self.sh(t, "git", "fetch", "-q", "origin")
        self.sh(t, "git", "merge", "-q", "-m", "m", "origin/main")
        self.lets("review", t, self.findings(*closed))
        self.commit(t, files={"app/new.py": "b\n"})
        self.refuses(
            "review",
            t,
            self.findings(*closed),
            says="101 lines outside of tests changed since the last round, and 100 may",
        )
        (self.clone / "jig.toml").write_text("check = []\n[pull_request]\ncorrection_lines = 0\n")
        self.refuses("review", t, self.findings(*closed), says="and 0 may")

    def test_what_a_person_made_of_a_merge_counts(self):
        t = self.t
        self.two_rounds()
        commit = self.sh(t, "git", "rev-parse", "HEAD")
        self.move_main({"app/add.py": "main\n"})
        self.sh(t, "git", "fetch", "-q", "origin")
        self.sh(t, "git", "merge", "-q", "origin/main", ok=True)
        self.commit(t, files={"app/add.py": "both\n" * 50})
        self.assertGreater(self.project().at(t).lines_since(commit)["app/add.py"], 49)

    def test_a_failed_run_of_ci_after_the_last_round(self):
        t = self.t
        self.two_rounds()
        commit = self.sh(t, "git", "rev-parse", "HEAD")
        self.commit(t, files={"app/add.py": "x = 3\n"})
        fix = self.findings("corrected: The linter complains", "tested by: the job lint of CI")

        def ci(conclusion, job="lint", sha=commit):
            with self.change() as w:
                w["runs"] = {"own": [{"id": 5, "head_sha": sha, "conclusion": conclusion}]}
                w["jobs"] = {"5": [{"name": job, "conclusion": "failure"}]}

        self.refuses("review", t, fix, says="GitHub knows of no failed run")
        for end in ("success", None):
            ci(end)
            self.refuses("review", t, fix, says="GitHub knows of no failed run")
        ci("failure", sha="b" * 40)
        self.refuses("review", t, fix, says="GitHub knows of no failed run")
        ci("failure", "unit")
        self.refuses("review", t, fix, says="none of the jobs that failed: unit")
        (self.clone / "jig.toml").write_text("check = []\n[ci]\nignore = ['lint']\n")
        self.allow()
        ci("failure")
        self.refuses("review", t, fix, says="GitHub knows of no failed run")
        (self.clone / "jig.toml").write_text("check = []\n")
        self.allow()
        self.lets("review", t, fix, says="after round 2, corrected: The linter complains")
        self.lets("check", t, says="ready")
        # The old run is no reason for another change.
        self.commit(t, files={"app/add.py": "x = 4\n"})
        self.refuses("review", t, fix, says="GitHub knows of no failed run")

    def test_a_branch_that_was_written_anew(self):
        self.two_rounds(*REAL)
        self.sh(self.t, "git", "commit", "-q", "--amend", "-m", "Other")
        self.commit(self.t, files={"app/add.py": "x = 3\n"})
        self.sh(self.t, "git", "reset", "-q", "--soft", "origin/main")
        self.commit(self.t)
        self.refuses(
            "review",
            self.t,
            self.findings("corrected: It loses the last line", "tested by: test_add"),
            says="is not below this one",
        )

    def test_the_base_begins_no_new_round(self):
        t = self.t
        self.reviewed(t, says="round 1 of 2")
        self.move_main({"web/a.js": "z\n"})
        self.sh(t, "git", "fetch", "-q", "origin")
        self.sh(t, "git", "merge", "-q", "-m", "m", "origin/main")
        self.lets("check", t)
        self.reviewed(t, says="round 1 of 2")
        # Also if the lines around the change are others now.
        self.move_main({"app/add.py": "import os\n" * 9 + (self.clone / "app/add.py").read_text()})
        self.sh(t, "git", "fetch", "-q", "origin")
        self.sh(t, "git", "merge", "-q", "-m", "m", "-X", "ours", "origin/main")
        self.refuses("check", t, says="which is no new round")
        self.reviewed(t, says="round 1 of 2")
        self.commit(t, files={"app/add.py": "x = 2\n"})
        self.reviewed(t, says="round 2 of 2")
        # The branch has its rounds, and another one has none yet.
        self.sh(t, "git", "switch", "-qc", "smaller")
        self.reviewed(t, says="round 1 of 2")

    def test_no_finding_gets_lost(self):
        t = self.t
        self.reviewed(t, *REAL, says="1 real")
        self.refuses("review", t, self.findings(), says="It loses the last line: it was found in this round")
        self.reviewed(t, "not real: it loses the last line", "because: app/add.py:1 has it")
        self.lets("check", t)
        self.reviewed(t, *REAL, says="1 real")
        self.refuses("check", t, says="found something real")

    def test_the_line_has_to_be_there(self):
        for line in ("app/add.py:2 runs once", "app/gone.py:1 runs once"):
            self.refuses(
                "review", self.t, self.findings(NOT[0], "because: " + line), says="names no line that is there"
            )
        self.reviewed(self.t, *NOT)

    def test_what_nobody_could_show_goes_to_the_person(self):
        self.lets("install")
        t, text = self.t, self.top / "text"
        text.write_text("Text.")
        self.reviewed(t, *ASK, *LATER, says="FOR THE PERSON")
        self.lets(
            "check", t, says="FOR THE PERSON, because nobody could show whether it is true: Two at once lose a record"
        )
        self.lets("open", t, "own", "Title", text, says="a person decides about a finding first")
        self.assertEqual([c[4] for c in self.calls("gh", "pr", "merge")], ["--disable-auto"])
        self.commit(t, files={"app/add.py": "x = 2\n"})
        self.assertIn("FOR THE PERSON", self.reviewed(t))
        with self.change() as w:
            w["pulls"][0]["mergeable"] = "CONFLICTING"
        self.lets("push", t, "own", "it did conflict", says="a person decides about a finding first")
        self.answer("Good enough")
        self.assertNotIn("FOR THE PERSON", self.lets("check", t))
        with self.change() as w:
            w["pulls"].clear()
        self.lets("open", t, "own", "Title", text, says="it merges by itself")

    def test_an_answer_later_takes_the_question_back(self):
        self.reviewed(self.t, *ASK)
        self.assertNotIn(
            "FOR THE PERSON",
            self.reviewed(self.t, "real: " + ASK[0][5:], "shown by: two runs of add at once", says="1 real"),
        )

    def test_the_lead_suggests_and_only_a_person_decides(self):
        t, why = self.t, "the correction is\n\x1b[2Jlarge, and 私は読んでいない"
        self.refuses("decide", t, "--suggest", "good", "--because", why, says="NOT SUGGESTED: nobody has reviewed own")
        self.two_rounds(*REAL)
        self.commit(t, files={"app/add.py": "x = 3\n" * 130})
        for more in (("--suggest", "good"), ("--because", why), ("--suggest", "good", "--because", why)):
            self.refuses("decide", *([t] if len(more) < 4 else []), *more, says="it needs all of this")
        for bad in ("", "x" * 301):
            self.refuses("decide", t, "--suggest", "good", "--because", bad, says="needs your reason")
        before = self.project().state.get("reviews", "own")
        self.lets("decide", t, "--suggest", "round", "--because", why, says="nothing is decided")
        # It is for the person, and it changes nothing for anybody else.
        self.lets("next", "own", says="PERSON   own: only a person can decide this, and a suggestion is ready\n")
        self.refuses("check", t, says="no other one")
        self.refuses("review", t, self.findings(), says="it had 2 rounds")
        self.refuses("decide", t, says="only a person can, in a terminal: jig decide")
        self.refuses("decide", says="only a person can, in a terminal: jig decide")
        after = self.project().state.get("reviews", "own")
        self.assertEqual({k: v for k, v in after.items() if k != "suggestion"}, before)
        said = self.answer("", at=None)
        for text in (
            "own: Change\n",
            "131 lines outside of tests changed since the last round, and 100 may",
            "real: It loses the last line\n    shown by: a file without a new line",
            f"git -C {t} diff ",
            "The lead suggests: one more round of review\n"
            "  Its reason, not checked by jig: the correction is \\x1b[2Jlarge, and 私は読んでいない\n",
            "  One more round of review: the lead has the change looked at again (suggested)\n",
        ):
            self.assertIn(text, said)
        self.assertNotIn("the whole diff, by an agent", said)
        found = self.project().state.get("reviews", "own")
        self.assertEqual(
            [d["why"] for d in found["decisions"]], ["the correction is \\x1b[2Jlarge, and 私は読んでいない"]
        )
        self.assertNotIn("suggestion", found)
        self.reviewed(t, says="round 3 of 3")

    def test_a_suggestion_is_about_the_change_as_it_was(self):
        t = self.t
        self.two_rounds(*REAL)
        self.lets("decide", t, "--suggest", "good", "--because", "it is only a comment")
        self.commit(t, files={"app/add.py": "x = 3\n"})
        said = self.answer("Change nothing", fails="nothing was changed")
        self.assertNotIn("suggest", said)
        self.assertIn("jig decide", self.lets("next", "own", says="NOW "))
        # Another answer to a finding of the same round makes it old too.
        self.sh(t, "git", "reset", "-q", "--hard", "HEAD~1")
        self.assertIn("suggest", self.answer("Change nothing", fails="nothing was changed"))
        self.reviewed(t, "real: " + REAL[0][6:], "shown by: another file without it", says="round 2 of 2")
        self.assertNotIn("suggest", self.answer("Change nothing", fails="nothing was changed"))
        # Another choice than the suggested one has no reason of the lead.
        self.lets("decide", t, "--suggest", "round", "--because", "nobody has read it")
        self.answer("Good enough")
        said = self.lets(
            "check", t, says="a person decided: they knew this: it had 2 of 2 rounds; real findings without"
        )
        self.assertNotIn("nobody has read it", said)

    def test_everything_is_shown_only_if_somebody_wants_it(self):
        self.two_rounds(*REAL)
        said = self.answer("Show everything", "One more round")
        before, after = said.split("Show everything", 1)
        self.assertNotIn("by an agent that did not write it", before)
        self.assertIn("round 1, ", after)
        self.assertIn("by an agent that did not write it", after)
        self.assertIn("decided by a person, ", self.answer("Show everything", None, fails="nothing was changed"))

    def test_without_a_folder_it_is_about_what_waits(self):
        nothing = "nothing waits for you"
        self.answer(at=None, fails=nothing)
        self.reviewed(self.t)
        self.answer(at=None, fails=nothing)
        self.commit(self.t, files={"app/add.py": "x = 2\n"})
        self.reviewed(self.t, *REAL, says="round 2 of 2")
        two = self.tree("two", {"docs/a.md": "x\n"})
        self.reviewed(two)
        self.assertIn("own: Change\n", self.answer(None, at=None, fails="nothing was changed"))
        # A question and a suggestion come before what only had its rounds.
        self.reviewed(two, *ASK)
        self.assertIn("two: Change\n", self.answer(None, at=None, fails="nothing was changed"))
        self.lets("decide", self.t, "--suggest", "round", "--because", "it is small")
        for no in ("", None, "Nothing now"):
            self.assertIn("  own: Change\n  two: Change\n", self.answer(no, at=None, fails="nothing was changed"))
        self.assertIn("could do: the second one", self.answer("two", "Good enough", at=None))
        self.assertIn("own: Change\n", self.answer("", at=None))
        self.answer(at=None, fails=nothing)
        # What was merged waits for nobody.
        self.reviewed(two, *ASK[:1], "could do: something else")
        self.sh(two, "git", "push", "-q", "origin", "two:main", env={"JIG_BY_HAND": "1"})
        self.sh(two, "git", "fetch", "-q")
        self.answer(at=None, fails=nothing)

    def test_what_changes_while_the_person_reads(self):
        self.two_rounds(*REAL)

        def pick(*_):
            self.commit(self.t, files={"app/add.py": "harm = 1\n"})
            return 1

        again = self.assertRaisesRegex(Refused, "look again")
        with self.person(), unittest.mock.patch.object(choose, "pick", pick), again:
            review.decide(self.project(), self.t)
        self.refuses("check", self.t, says="no other one")

    def test_an_old_record_is_still_good(self):
        self.two_rounds(*REAL)
        state = self.project().state
        old = state.get("reviews", "own")
        old["decisions"].append(
            {"when": "2030-01-01 10:00", "what": "round", "why": "it is small", "commit": "0" * 40, "asked": []}
        )
        state.put("reviews", "own", old)
        self.refuses("check", self.t, says="found something real")
        self.assertIn("because: it is small", self.answer("Show everything", "One more round"))
        self.commit(self.t, files={"app/add.py": "x = 3\n"})
        self.reviewed(self.t, says="round 3 of 4")

    def test_in_a_real_terminal(self):
        self.two_rounds(*REAL)
        self.lets("decide", self.t, "--suggest", "good", "--because", "the finding is only about a name")
        command = [sys.executable, "-B", ROOT / "bin/jig", "decide"]
        for key, code in ((b"\x1b", 1), (b"\x03", 1), (b"4", 1), (b"\r", 0)):
            with Terminal(command, cwd=self.clone) as t:
                t.until("> 2. Good enough")
                t.until("q changes nothing")
                time.sleep(choose.EARLY + 0.1)
                t.type(key)
                self.assertEqual(t.end(), code, t.said)
                self.assertIn("nothing was changed" if code else "a person decided: the finding is only", t.said)
                self.assertEqual(t.now(), t.settings)
            if code:
                self.assertEqual(self.project().state.get("reviews", "own")["decisions"], [])
        self.lets("check", self.t, says="a person decided: the finding is only about a name")

    def test_when_it_is_refused(self):
        t = self.t
        self.assertRaisesRegex(Refused, "nobody has reviewed own yet", self.answer)
        self.write(t, {"new": ""})
        self.refuses("review", t, self.findings(), says="something is not committed")
        (t / "new").unlink()
        self.reviewed(t)
        done = subprocess.run(
            [sys.executable, ROOT / "bin/jig", "decide", t],
            cwd=self.clone,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertIn("only a person can, in a terminal", done.stderr)
        self.sh(t, "git", "switch", "-q", "--detach")
        self.refuses("review", t, self.findings(), says="no branch is checked out")
        (self.clone / "jig.toml").write_text("[[evidence]]\nname = 'review'\nbelongs_to = 'patch'\ncommand = 'true'\n")
        self.refuses("review", t, self.findings(), says="only its result counts")

    def test_a_new_branch_of_the_same_name_begins_anew(self):
        self.reviewed(self.t, *REAL, says="round 1")
        self.sh(self.clone, "git", "worktree", "remove", "--force", str(self.t))
        self.sh(self.clone, "git", "branch", "-qD", "own")
        brief = self.top / "brief"
        brief.write_text("x")
        self.lets("work", "own", "--kind", "feature", "--touches", "app/sub.py", "--brief", brief)
        self.assertIsNone(self.project().state.get("reviews", "own"))


GOALS = "# What counts\n\n1. **No lost data**\n   Seen by: a test stops it at every step\n2. Fast\n   Seen by: under a second\n"


class Goals(World):
    settings = "check = []\nevidence = []\n"

    def write_goals(self, text):
        self.write(self.clone, {settings.GOALS: text})
        self.allow()

    def test_who_is_told(self):
        self.lets("goal", says="nobody has written it down")
        self.lets("init", says="goals.md")
        self.allow()
        self.lets("goal", says="is still a draft")
        self.assertEqual(self.project().instructions(), "")
        self.write(self.clone, {settings.GOALS: GOALS})
        self.lets("goal", says="is shown once a person has run")
        self.refuses("step", says="NOT ALLOWED")
        self.allow()
        self.lets("goal", says="1. **No lost data**")
        self.lets("install")
        self.assertIn("No lost data", (self.home / ".nook/nook.toml").read_text())
        brief = self.top / "brief"
        brief.write_text("x")
        said = self.lets("work", "own", "--kind", "feature", "--touches", "app/sub.py", "--brief", brief)
        self.assertIn("No lost data", Path(said.split("Read ")[1].split(" in full")[0]).read_text())
        # An agent with old goals does not begin.
        self.write_goals(GOALS.replace("Fast", "Small"))
        self.refuses("start", 12, "--kind", "feature", "--touches", "app/add.py", says="missing or old")

    def test_what_is_refused(self):
        self.assertEqual(settings.parse_goals(GOALS + "<!-- <a comment here>\n -->"), GOALS.strip())
        self.assertEqual(settings.parse_goals(ways.text("templates", "goals.md")), "")
        for text, says in (
            (GOALS + "- more\n" * 36, "at most 40"),
            (GOALS + "x" * 4000, "at most 40"),
            ("Be good.", "has no goals"),
            (GOALS + "3. Nice\n", "goal 3 does not say"),
        ):
            with self.assertRaisesRegex(Refused, re.escape(says)):
                settings.parse_goals(text)
        self.lets("goal")
        self.write_goals(GOALS + "- more\n" * 35)
        self.lets("goal", says="No lost data")
        self.write_goals(GOALS + "- more\n" * 36)
        self.refuses("goal", says="at most 40")


class Effects(World):
    settings = """
[[check]]
name = "count"
command = "test ! -e broken"
[[evidence]]
name = "review"
belongs_to = "patch"
[[evidence]]
name = "words"
belongs_to = "patch"
[[evidence]]
name = "suite"
belongs_to = "commit"
command = "test ! -e red"
[[forbid]]
pattern = "TODO"
reason = "finish it"
[[forbid]]
pattern = "Bot"
in = ["commit"]
reason = "no signature"
[[forbid]]
pattern = "shot"
in = ["pull_request"]
reason = "attach it"
refuse = false
"""
    ALL = [
        "check count",
        "evidence review",
        "evidence suite",
        "evidence words",
        "forbid attach it",
        "forbid finish it",
        "forbid no signature",
    ]

    def quiet(self):
        """The rules that `rework 1` calls quiet, for a pull request that was opened just now."""
        said = self.lets("rework", 1, says="rules that refused nothing")
        return sorted(re.findall(r"(?m)^    ((?:check|evidence|forbid) .*)$", said))

    def begin(self):
        self.lets("install")
        time.sleep(0.01)
        at = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{int(time.time() % 1 * 1e6):06}+00:00"
        self.pull("old", state="MERGED", createdAt=at)

    def test_each_kind_counts(self):
        self.begin()
        self.assertEqual(self.quiet(), self.ALL)
        t = self.tree("own", {"red": "", "broken": "", "app/add.py": "TODO\n"})
        left = list(self.ALL)
        self.refuses("evidence", "suite", t, says="NOT NOTED")
        left.remove("evidence suite")
        self.assertEqual(self.quiet(), left)
        self.reviewed(t, *REAL, says="1 real")
        left.remove("evidence review")
        self.assertEqual(self.quiet(), left)
        self.refuses("step", t, says="finish it")
        left.remove("forbid finish it")
        left.remove("check count")
        self.assertEqual(self.quiet(), left)
        self.assertIn("evidence words", self.quiet())
        self.commit(t, "By Bot", {"docs/a.md": "z"})
        text = self.top / "text"
        text.write_text("a shot")
        self.refuses("check", t, "--body", text, says="no signature")
        self.assertEqual(self.quiet(), [])

    def test_from_a_task_that_may_not_write_our_records(self):
        self.begin()
        t = self.tree("own", {"broken": ""})
        folder = self.project().state.folder / "effects"
        folder.mkdir(exist_ok=True)
        folder.chmod(0o500)
        self.addCleanup(folder.chmod, 0o700)
        with unittest.mock.patch.dict("os.environ", {"NOOK_TASK_ID": "1"}):
            self.refuses("step", t, says="count fails")
        self.assertNotIn("check count", self.quiet())

    def test_not_too_early(self):
        self.pull("a", state="MERGED")
        self.lets("rework", 2, says="too early to say, with 1 of 2")
        with self.change() as w:
            w["pulls"][0]["createdAt"] = "2020-01-01T00:00:00Z"
        self.assertEqual(self.quiet(), [])
        self.lets("rework", 1, says="too new to say: forbid finish it")

    def test_the_decision(self):
        self.assertEqual(effects.quiet({"a": 1, "b": 1, "c": 9, "d": 9}, {"a": 2, "b": 6, "d": 9}, 5), (["a"], ["c"]))

    def test_gates_of_nook_are_not_judged(self):
        (self.clone / "jig.toml").write_text("")
        self.assertEqual(effects.rules(self.project()), [("evidence", "review")])


if __name__ == "__main__":
    unittest.main()
