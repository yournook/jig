"""Everything that belongs to a pull request, in every order."""

import contextlib
import io
import unittest
from collections import deque

from orders import Orders

from jig import evidence, review


class Records(Orders):
    def test_only_a_complete_change_is_ready_in_every_order(self):
        """What is on record here is worked out a second time, from what was done, and compared with what
        `check` says. States that are the same for both are tried once."""
        t = self.tree("own", {"app/add.py": "x = 0\n"})
        count = [0]

        def edit(file):
            count[0] += 1
            self.commit(t, files={file: f"x = {count[0]}\n"})

        def reviewed():
            code, said = self.jig("review", t, self.findings())
            if code:
                self.assertIn("it had", said)
                with contextlib.redirect_stdout(io.StringIO()):
                    answers = iter(("1", "one more is needed"))
                    review.decide(self.project(), t, ask=lambda _: next(answers))
                self.reviewed(t)

        def agree():
            with contextlib.redirect_stdout(io.StringIO()):
                evidence.agree(self.project(), t, "screens", ask=lambda _: "yes")

        def merge():
            self.sh(t, "git", "fetch", "-q")
            self.sh(t, "git", "merge", "-q", "--no-edit", "origin/main")

        # What each act does, and what is true then. A state says what holds: reviewed, tested, up to
        # date with the base, and for the screens: "" for no change, "new", or "agreed".
        def after(name, s):
            reviewed_, tested, fresh, screen = s
            return {
                "edit": (False, False, fresh, screen),
                "draw": (False, False, fresh, "new"),
                "review": (True, tested, fresh, screen),
                "test": (reviewed_, fresh or tested, fresh, screen),
                "agree": (reviewed_, tested, fresh, screen and "agreed"),
                "main": (reviewed_, tested, False, screen),
                "merge": (reviewed_, tested and fresh, True, screen),
            }[name]

        acts = {
            "edit": lambda: edit("app/add.py"),
            "draw": lambda: edit("docs/a.md"),
            "review": reviewed,
            "test": lambda: self.jig("evidence", "tests", t),
            "agree": agree,
            "main": lambda: self.move_main({"web/a.js": f"{count[0]}\n"}),
            "merge": merge,
        }
        begin = (False, False, True, "")
        found, todo = {begin: self.keep("0")}, deque([begin])
        while todo:
            state = todo.popleft()
            for name, act in acts.items():
                new = after(name, state)
                if (
                    name == "agree"
                    and not state[3]
                    or name == "main"
                    and not state[2]
                    or new == state
                    and name != "edit"
                ):
                    continue
                self.back_to(found[state])
                count[0] += 1
                act()
                complete = new[0] and new[1] and new[2] and new[3] in ("", "agreed")
                code, said = self.jig("check", t)
                self.assertEqual(code == 0, complete, f"{state} {name}: {said}")
                if new not in found:
                    found[new] = self.keep(str(len(found)))
                    todo.append(new)
        self.assertEqual(len(found), 24)


if __name__ == "__main__":
    unittest.main()
