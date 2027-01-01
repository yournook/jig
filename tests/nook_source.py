"""Compares the names of nook that jig uses with the source of nook: `python3 tests/nook_source.py DIR`

It is not one of the tests of jig, because jig works without nook. Run it with a new version of nook, before
you say that jig works with that one."""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jig import nook  # noqa: E402


class Source(unittest.TestCase):
    folder = Path()

    def test_every_name_is_there(self):
        source = self.folder
        docs = {f: f.read_text() for f in Path(source, "docs").rglob("*.md")}
        everything = "\n".join(docs.values())
        code = "\n".join(f.read_text() for f in Path(source, "crates").rglob("*.rs"))
        for command, options in nook.COMMANDS.items():
            self.assertTrue(re.search(rf"\bnook {command}\b", everything), command)
            cli = Path(source, "crates/nook-cli/src", command.split()[0] + ".rs").read_text()
            for option in options:
                field = rf"#\[arg\((?:\s*long\b)[^\]]*\]\s+(?:pub )?{option[2:]}:"
                self.assertTrue(re.search(field, cli), f"{command} {option}")
        shape = Path(source, "docs", "status-json.md").read_text()
        answers = [json.loads(x) for x in re.findall(r"(?ms)^```json\n(.*?)^```", shape)]
        listed = next(a["tasks"][0] for a in answers if a.get("tasks"))
        one = next(a["task"] for a in answers if "checks" in a.get("task", {}))
        self.assertEqual({a["version"] for a in answers if "version" in a}, {nook.VERSION})
        self.assertLessEqual(set(nook.IN_LIST), set(listed))
        self.assertLessEqual(set(nook.IN_TASK), set(one))
        self.assertLessEqual(set(nook.IN_RESULT), set(one))
        self.assertLessEqual(set(nook.IN_RUN), set(one["agent_runs"][0]))
        needs_you = Path(source, "docs", "status-json", "needs-you.md").read_text()
        named = set(re.findall(r"(?m)^\| `(\w+)` \|", needs_you))
        self.assertLessEqual({*nook.IN_NEEDS_YOU, *nook.IN_CAUSE, *nook.HELD_BACK, nook.PUSH_FAILED}, named)
        self.assertLessEqual(set(nook.IN_CHECK), set(one["checks"][0]))
        self.assertLessEqual(set(nook.IN_ISSUE), set(one["issue"]))
        self.assertLessEqual(set(nook.IN_PULL_REQUEST), set(one["pull_request"]))
        states = next(line for line in shape.splitlines() if line.startswith("| `state` | string | `waiting`"))
        self.assertLessEqual(nook.STATES, set(re.findall(r"`([a-z_]+)`", states)))
        for name in nook.VARIABLES | {*nook.AGENT_KEYS, *nook.GATE_KEYS}:
            self.assertTrue(f'"{name}"' in code, name)


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1], "crates", "nook-cli").is_dir():
        sys.exit("usage: python3 tests/nook_source.py DIR, with the folder of the source of nook")
    Source.folder = Path(sys.argv.pop())
    unittest.main()
