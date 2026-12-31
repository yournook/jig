"""The names of nook that jig uses are all in one place, `jig/nook.py`."""

import re
import unittest

from world import ROOT

from jig import nook

FILES = [f for end in ("*.py", "*.md", "*.toml", "*.sh") for f in ROOT.rglob(end) if "tests" not in f.parts]
SAID = re.compile(r"\bnook ((?:task|project) [a-z][a-z-]*|init|run|status|lead)\b([^`\n]*)")


def named(text):
    """The commands of nook that a text names, with their options."""
    fences = "\n".join(re.findall(r"(?ms)^```\w*\n(.*?)^```", text))
    code = re.findall(r"`(nook [^`\n]+)`", text) + re.findall(r"(?m)^(nook .*)$", fences)
    code += re.findall(r"(?:: |\"|')(nook (?:task|project|init) ?[^\"'\n]*)", text)
    for line in code:
        m = SAID.match(line)
        yield (m[1], set(re.findall(r"(?<!\S)--[a-z][a-z-]*", m[2]))) if m else (line, set())


class Names(unittest.TestCase):
    def test_what_it_finds(self):
        self.assertEqual(list(named("Use `nook task rerun-ci TASK` now")), [("task rerun-ci", set())])
        self.assertEqual(list(named("```sh\nnook run --early 1\n```")), [("run", {"--early"})])
        self.assertEqual(list(named("`nook conflicts`")), [("nook conflicts", set())])

    def test_code_and_texts_name_only_commands_in_the_list(self):
        found = set()
        for file in FILES:
            for command, options in named(file.read_text()):
                self.assertIn(command, nook.COMMANDS, file)
                self.assertLessEqual(options, nook.COMMANDS[command], file)
                found.add(command)
        # What only the texts name has to be named there, or else the list has something old.
        self.assertEqual(set(nook.COMMANDS) - found, {"run", "task approve", "task pr"} - found)

    def test_variables(self):
        for file in FILES:
            for name in re.findall(r"\bNOOK_[A-Z]+(?:_[A-Z]+)*", file.read_text()):
                self.assertIn(name, nook.VARIABLES, file)

    def test_states_and_keys(self):
        self.assertLessEqual(nook.DONE | {"needs_review"}, nook.STATES)
        text = "".join(f.read_text() for f in (ROOT / "jig").glob("*.py"))
        for key in nook.AGENT_KEYS | nook.GATE_KEYS:
            self.assertIn(f'"{key}"', text)


if __name__ == "__main__":
    unittest.main()
