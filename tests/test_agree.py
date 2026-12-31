"""What only a person agrees to, and the program that shows the screens of nook."""

import contextlib
import importlib.util
import io
import subprocess
import sys
import unittest

from world import ROOT, World

from jig import evidence, settings
from jig.run import Refused

SCREENS = ROOT / "examples" / "nook" / "jig" / "screens.py"


class Agree(World):
    settings = """check = []
[[evidence]]
name = "screens"
belongs_to = "files"
only = ["docs/**"]
command = "printf 'the new screen\\\\033[2J'; test ! -e fail"
person = true
[[evidence]]
name = "plain"
belongs_to = "files"
only = ["web/**"]
command = "echo seen"
"""

    def answer(self, folder, said, name="screens"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            evidence.agree(self.project(), folder, name, ask=lambda _: said)
        return out.getvalue()

    def test_only_a_person_agrees_and_that_holds_for_the_files(self):
        t = self.tree("own", {"docs/a.md": "drawn\n"})
        self.refuses("check", t, says="a person has to agree, in a terminal: jig agree screens")
        self.refuses("evidence", "screens", t, says="only a person can agree")
        self.refuses("note", "screens", t, "the person said that it is fine", says="has a command")
        done = subprocess.run(
            [sys.executable, ROOT / "bin/jig", "agree", "screens", t],
            cwd=self.clone,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )
        self.assertEqual(done.returncode, 1)
        self.assertIn("this is not a terminal, and only a person can agree", done.stderr)
        for no in ("", "no", "the title is too long"):
            self.assertRaisesRegex(Refused, "nothing was recorded", self.answer, t, no)
        self.refuses("check", t, says="a person has to agree")
        said = self.answer(t, "yes")
        self.assertIn("the new screen", said)
        self.assertNotIn("\x1b", said)
        self.lets("check", t, says="a person agreed")
        # The rest of the change comes after it, and the base branch too.
        self.commit(t, files={"app/add.py": "x = 1\n"})
        self.move_main({"README.md": "new\n"})
        self.sh(t, "git", "fetch", "-q")
        self.sh(t, "git", "merge", "-q", "--no-edit", "origin/main")
        self.lets("check", t, says="a person agreed")
        # Another screen is another question, and so is one that is gone.
        self.commit(t, files={"docs/a.md": "drawn anew\n"})
        self.refuses("check", t, says="a person has to agree")
        self.commit(t, files={"docs/a.md": "drawn\n"})
        self.lets("check", t, says="a person agreed")
        (t / "docs/b.md").unlink()
        self.commit(t)
        self.refuses("check", t, says="a person has to agree")

    def test_work_that_goes_on_elsewhere_does_not_keep_the_person_from_agreeing(self):
        t = self.tree("own", {"docs/a.md": "drawn\n", "app/add.py": "x = 1\n"})
        (t / "docs/new.md").write_text("not committed\n")
        self.assertRaisesRegex(Refused, "commit these first.*docs/new.md", self.answer, t, "yes")
        (t / "docs/new.md").unlink()
        (t / "app/add.py").write_text("x = 2\n")
        (t / "app/new.py").write_text("y = 1\n")
        self.answer(t, "yes")
        self.commit(t)
        self.lets("check", t, says="a person agreed")

    def test_when_there_is_nothing_to_agree_to(self):
        t = self.tree("own", {"app/add.py": "x = 1\n"})
        self.lets("check", t)
        self.assertRaisesRegex(Refused, "nothing changes in docs", self.answer, t, "yes")
        self.assertRaisesRegex(Refused, "nobody has to agree to plain", self.answer, t, "yes", "plain")
        self.commit(t, files={"docs/a.md": "x\n", "fail": ""})
        self.assertRaisesRegex(Refused, "what would show it failed", self.answer, t, "yes")

    def test_evidence_about_files_stays_while_they_do(self):
        t = self.tree("own", {"web/a.js": "x\n"})
        self.lets("evidence", "plain", t, says="seen")
        self.commit(t, files={"app/add.py": "x = 1\n"})
        self.lets("check", t, says="plain")
        self.commit(t, files={"web/a.js": "y\n"})
        self.refuses("check", t, says="no plain")

    def test_what_the_settings_have_to_say(self):
        for text, says in (
            ('belongs_to = "files"\ncommand = "x"', "only` is missing"),
            ('belongs_to = "patch"\nperson = true\ncommand = "x"', "only` is missing"),
            ('belongs_to = "files"\nperson = true\nonly = ["a"]', "command` is missing"),
        ):
            self.assertRaisesRegex(Refused, says, settings.parse_project, f'[[evidence]]\nname = "a"\n{text}')


class Screens(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("screens", SCREENS)
        self.screens = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.screens)

    def test_each_difference_is_there_once(self):
        old, new = ["top", "  keys", "end"], ["top", "  more", "end"]
        said = self.screens.report(
            {"a": (old, new), "b": (old, new), "c": (None, ["x"]), "d": (["x"], None), "e": (old, old)}
        )
        self.assertEqual(said.count("  -   keys"), 1)
        self.assertIn("1. in a and 1 more\n  -   keys\n  +   more", said)
        self.assertIn("new: c\n    x", said)
        self.assertIn("gone: d", said)
        self.assertIn("only the colors differ: e", said)
        many = {str(n): ([], [str(n)]) for n in range(self.screens.MOST + 2)}
        self.assertIn("2 more differences are not shown", self.screens.report(many))

    def test_the_looks_are_no_rows(self):
        self.assertEqual(self.screens.shown("a\nb\n--- looks\n..\n"), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
