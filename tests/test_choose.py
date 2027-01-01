"""How a person chooses, with real keys in a terminal."""

import signal
import sys
import termios
import time
import unittest
import unittest.mock

from terminal import Terminal
from world import ROOT

from jig import choose
from jig.run import Refused

WIDE = [
    "One more round of review, which looks only at what is new since then",
    "今のままで十分に良いので、もう一度見なくて良い",
    "No",
]
KEYS = "q changes nothing"


def ask(code, columns=80, env=None):
    """A program that asks, in a terminal. The short waits count for tests of their own only."""
    begin = f"import signal, sys; sys.path.insert(0, {str(ROOT)!r})\nfrom jig import choose\nchoose.EARLY = 0\n"
    # Tests that run in the background can have these signals turned off.
    begin += "signal.signal(signal.SIGINT, signal.default_int_handler); signal.signal(signal.SIGHUP, signal.SIG_DFL)\n"
    return Terminal([sys.executable, "-B", "-c", begin + code], columns, env=env or {})


class Keys(unittest.TestCase):
    def test_each_key(self):
        cases = (
            ([b"\r"], 1),
            ([b"\n"], 1),
            ([b"\x1b[A", b"\r"], 0),
            ([b"\x1bOA", b"\r"], 0),
            ([b"\x1b[B", b"\r"], 2),
            ([b"\x1bOB", b"\r"], 2),
            # The list ends at both ends.
            ([b"\x1b[A"] * 5 + [b"\x1b[B", b"\r"], 1),
            ([b"\x1b[B"] * 5 + [b"\r"], 2),
            ([b"1"], 0),
            ([b"3"], 2),
            # What is no key of ours changes nothing: letters, other numbers, Delete, Ctrl-Up, and text from elsewhere.
            ([b"y", b"Y", b" ", b"0", b"4", b"\x1b[3~", b"\x1b[1;5A", "はい".encode(), b"\x1a", b"\r"], 1),
            ([b"q"], None),
            ([b"\x03"], None),
            ([b"\x04"], None),
            ([b"\x1b"], None),
            ([b"\x1b[B", b"\x1b"], None),
        )
        code = f"for _ in range({len(cases)}): print('GOT', choose.pick('Which?', 'abc', 1), end=';\\n', flush=True)"
        with ask(code) as t:
            for n, (keys, chosen) in enumerate(cases, 1):
                t.until("Which?", n)
                t.until(KEYS, after="Which?")
                self.assertFalse(t.now()[3] & (termios.ICANON | termios.ECHO))
                t.type(*keys)
                t.until(";", n)
                self.assertEqual(t.said.split("GOT ")[n].split(";")[0], str(chosen), keys)
                self.assertNotIn("はい", t.said)
            self.assertEqual(t.end(), 0)
            self.assertEqual(t.now(), t.settings)

    def test_a_program_that_never_asks_cannot_hold_the_tests_up(self):
        with (
            self.assertRaisesRegex(AssertionError, "'Which' did not come before it ended with 1: (?s:.)*SyntaxError"),
            ask("(") as t,
        ):
            t.until("Which")
        with ask("import time; time.sleep(99)") as t:
            t.limit = 0
            for wait in (lambda: t.until("Which"), t.end):
                self.assertRaisesRegex(AssertionError, "has not ended after", wait)
        self.assertEqual(t.child.returncode, -signal.SIGKILL)
        # Nor can one that never stops to write.
        with ask("while True: print('more')") as t:
            t.limit = time.monotonic() + 0.5
            self.assertRaisesRegex(AssertionError, "has not ended after", t.end)

    def test_an_arrow_in_parts(self):
        with ask("choose.REST = 30\nprint('GOT', choose.pick('Which?', 'abc', 0))") as t:
            t.until(KEYS)
            for part in (b"\x1b", b"[", b"B", b"\x1b", b"OB"):
                t.type(part)
                time.sleep(0.05)
            t.type(b"\r")
            t.end()
            self.assertIn("GOT 2", t.said)

    def test_more_than_nine(self):
        for keys, chosen in (((b"1", b"2", b"\r"), 11), ((b"9", b"9", b"\r"), 12), ((b"2", b"\x1b[B", b"\r"), 2)):
            with ask("print('GOT', choose.pick('Which?', 'abcdefghijklm', 12))") as t:
                t.until(KEYS)
                self.assertIn("or a number and Enter", t.said)
                t.type(*keys)
                t.end()
                self.assertIn(f"GOT {chosen}\n", t.said)

    def test_an_earlier_key_answers_nothing(self):
        code = "import time; print('busy', flush=True); time.sleep(1)\nprint('GOT', choose.pick('Which?', 'abc', 1))"
        with ask(code) as t:
            t.until("busy")
            t.type(b"\r1\r")
            t.until(KEYS)
            t.type(b"3")
            t.end()
            self.assertIn("GOT 2", t.said)
        # Also one that comes in the moment in which the list appears.
        with ask("choose.EARLY = 60\nprint('GOT', choose.pick('Which?', 'abc', 1))") as t:
            t.until(KEYS)
            t.type(b"\r", b"3")
            t.end()
            self.assertIn("GOT 2", t.said)

    def test_the_terminal_is_set_back_whatever_happens(self):
        for s, code in ((signal.SIGTERM, 143), (signal.SIGHUP, 129), (signal.SIGINT, -signal.SIGINT)):
            with ask("choose.pick('Which?', 'abc', 1)") as t:
                t.until(KEYS)
                self.assertNotEqual(t.now(), t.settings)
                t.child.send_signal(s)
                self.assertEqual(t.end(), code)
                self.assertEqual(t.now(), t.settings)
        with ask(
            "def broken(_): raise ValueError('broken')\nchoose._key = broken\nchoose.pick('Which?', 'abc', 1)"
        ) as t:
            self.assertEqual(t.end(), 1)
            self.assertIn("Traceback", t.said)
            self.assertEqual(t.now(), t.settings)


class Looks(unittest.TestCase):
    def test_the_list_is_there_once_however_wide_it_is(self):
        for columns in (20, 31, 80, 200):
            with ask(f"print('before'); print('GOT', choose.pick('Which?', {WIDE!r}, 2))", columns) as t:
                drawn = [text for text, _ in choose.rows(WIDE, 1, columns)]
                t.until(drawn[-1])
                t.type(b"\x1b[A", b"\x1b[A", b"\x1b[A", b"\x1b[B", b"x")
                t.until("\x1b[J", 5)
                t.until(drawn[-1], 6)
                self.assertEqual(t.screen(choose._cells)[:-1], ["before", "", "Which?", *drawn])
                t.type(b"\r")
                t.end()
                shown = [r for r in t.screen(choose._cells) if r]
                self.assertEqual(shown[:2] + shown[-1:], ["before", "Which?", "GOT 1"])
                self.assertEqual(sum(r.startswith("> 2. ") for r in shown), 1)
                self.assertFalse([r for r in shown if r.startswith("  1. ")])

    def test_no_row_is_as_wide_as_the_terminal(self):
        for columns in range(20, 90):
            found = choose.rows([*WIDE, "x" * 300, "漢" * 99], 0, columns)
            self.assertLess(max(choose._cells(text) for text, _ in found), columns)
            # Nothing gets lost.
            self.assertEqual(sum(text.count("x") for text, _ in found), 300)
            self.assertEqual(sum(text.count("漢") for text, _ in found), 99)

    def test_without_colors_and_without_drawing(self):
        code = "print('GOT', choose.pick('Which?', 'abc', 1))"
        with ask(code) as t:
            t.until(KEYS)
            self.assertIn("\x1b[1m> 2. b", t.said)
        with ask(code, env={"NO_COLOR": "1"}) as t:
            t.until(KEYS)
            t.type(b"\x1b[B", b"\r")
            t.end()
            self.assertIn("GOT 2", t.said)
            self.assertNotIn("\x1b[1m", t.said)
        for first, env in (("", {"TERM": "dumb"}), ("", {"TERM": ""}), ("choose.termios = None\n", {})):
            with ask(first + code, env=env) as t:
                for n, wrong in enumerate(("", "0", "4", "y", "yes please"), 1):
                    t.until("nothing: ", n)
                    t.type(wrong + "\n")
                t.until("nothing: ", 6)
                t.type("3\n")
                t.end()
                self.assertIn("GOT 2", t.said)
                self.assertNotIn("\x1b", t.said)
                self.assertEqual(t.now(), t.settings)
        for leave in ("q\n", b"\x04"):
            with ask(code, env={"TERM": "dumb"}) as t:
                t.until("nothing: ")
                t.type(leave)
                t.end()
                self.assertIn("GOT None", t.said)

    def test_a_text_in_any_language(self):
        with ask("print('GOT', choose.pick('Which?', 'abc', 1), ascii(choose.line('Text: ')))") as t:
            t.until(KEYS)
            t.type(b"3")
            t.until("Text: ")
            t.type("題名が長い é\n")
            t.end()
            self.assertIn(f"GOT 2 {ascii('題名が長い é')}", t.said)

    def test_a_text_cannot_draw(self):
        self.assertEqual(choose.plain("a\x1b[2J\rb\n\tc\u202ed\u200b é漢"), r"a\x1b[2J\rb c\u202ed\u200b é漢")

    def test_only_a_terminal_answers(self):
        with unittest.mock.patch.object(sys, "stdin", open("/dev/null")) as null, self.assertRaisesRegex(Refused, "no"):
            self.addCleanup(null.close)
            choose.person("no")


if __name__ == "__main__":
    unittest.main()
