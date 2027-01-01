"""From everywhere, the next step leads to a merge, and nobody waits for nothing."""

import unittest
from collections import deque
from dataclasses import replace

import world  # noqa: F401

from jig.next import NOW, PERSON, UNKNOWN, WAIT, Seen, step


class Next(unittest.TestCase):
    def test_the_next_step_always_leads_to_a_merge(self):
        for begin in (
            Seen("task 1", folder="/t", task=1, state="running", branch="b"),
            Seen("own", folder="/t", branch="b", changed=False),
        ):
            follows, todo, ends = {}, deque([begin]), set()
            while todo:
                s = todo.popleft()
                if s in follows:
                    continue
                said = step(s)
                self.assertNotEqual(said.who, UNKNOWN, s)
                if said.rank == "ship":
                    self.assertFalse(
                        s.lacks
                        or s.agree
                        or s.suggested
                        or s.behind
                        or s.found_real
                        or not s.clean
                        or not s.gates_on_tip,
                        s,
                    )
                if said.rank == "merge" or said.who == WAIT and "by itself" in said.why:
                    ends.add(s)
                follows[s] = set(successors(s, said))
                self.assertTrue(follows[s] or s in ends, f"nothing can happen anymore: {s}: {said}")
                todo.extend(follows[s])
            arrives, size = set(ends), 0
            while len(arrives) > size:
                size = len(arrives)
                arrives |= {s for s, of in follows.items() if of & arrives}
            self.assertEqual(set(follows) - arrives, set(), "no way leads from here to a merge")
            self.assertGreater(len(follows), 30)


FRESH = {"lacks": ("review", "tests"), "found_real": False, "question": False, "suggested": False}


def changed(s, **more):
    """The work after a new commit: what is on record is about another one."""
    return replace(s, **FRESH, pull_on_tip=False, gates_on_tip=s.task is None, **more)


def successors(s, said):
    """What can be there after the step that `step` names was done, or after what it waits for has ended."""
    if said.who == WAIT:
        if s.state == "running":
            done = changed(s, state="needs_review", behind=False)
            yield replace(done, gates_on_tip=True)
            yield replace(done, state="failed", gates_failed=("test",))
        elif not s.changed:
            yield changed(s, changed=True, clean=False)
        elif s.pull and s.ci == "running":
            yield replace(s, ci="passed")
            yield replace(s, ci="passed", merges_itself=True)
            yield replace(s, ci="failed", runs=(1,), logs_read=False)
            yield replace(s, ci="passed", conflicts=True, behind=True)
            yield replace(s, ci="passed", changes_asked=True)
        return
    command = said.commands[0]
    if "task fix" in command or "task resume" in command:
        yield replace(s, state="running", gates_failed=(), found_real=False)
    elif "task recheck" in command:
        yield replace(s, gates_on_tip=True)
        yield replace(s, state="failed", gates_failed=("test",))
    elif "status --short" in command:
        yield changed(s, clean=True)
        yield changed(s, clean=True, agree=("screens",))
        yield changed(s, clean=True, behind=True)
    elif "agree" in command:
        yield replace(s, agree=())
    elif "merge --no-edit" in command:
        yield changed(s, behind=False)
    elif said.rank == "correct":  # The next round after the correction.
        yield replace(changed(s), lacks=("tests",))
    elif said.rank == "proof":
        yield replace(s, lacks=())
        yield replace(s, lacks=(), question=True)
        yield replace(s, lacks=("review",), found_real=True)
        yield replace(s, lacks=("review",), suggested=True)
    elif said.rank == "ship":
        yield replace(
            s,
            state="passed" if s.task else "",
            pull=1,
            pull_on_tip=True,
            ci="running",
            runs=(),
            logs_read=False,
            conflicts=False,
            changes_asked=False,
        )
    elif "jig rerun" in command:
        yield replace(s, logs_read=True)
        yield replace(s, ci="running", runs=(), logs_read=False)
    elif said.who == NOW:  # Read what is wrong, and correct it.
        yield changed(s, clean=False)
    elif said.who == PERSON and "decide" in command:
        yield replace(s, question=False, suggested=False)


if __name__ == "__main__":
    unittest.main()
