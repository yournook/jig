"""What is pushed is what was checked, whoever commits meanwhile, and wherever it stops."""

import unittest

from orders import Orders


class Push(Orders):
    def test_what_is_pushed_is_what_was_checked(self):
        t = self.ready()
        for at, (_, said) in self.each_point(
            lambda _: self.commit(t, files={"app/add.py": "nobody has seen this\n"}),
            ("open", t, "own", "Title", self.text),
        ):
            for p in self.now()["pulls"]:
                there = self.sh(self.origin, "git", "show", f"{p['headRefOid']}:app/add.py")
                self.assertEqual(there, "x = 1", f"step {at}: {said}")

    def test_a_correction_that_is_pushed_was_checked(self):
        t = self.ready()
        self.lets("open", t, "own", "Title", self.text)
        with self.change() as w:
            w["pulls"][0]["mergeable"] = "CONFLICTING"
        self.commit(t, files={"app/add.py": "x = 2\n"})
        self.reviewed(t)
        self.lets("evidence", "tests", t)
        for at, (_, said) in self.each_point(
            lambda _: self.commit(t, files={"app/add.py": "nobody has seen this\n"}),
            ("push", t, "own", "it did conflict"),
        ):
            there = self.sh(self.origin, "git", "show", "own:app/add.py")
            self.assertIn(there, ("x = 1", "x = 2"), f"step {at}: {said}")

    def test_opening_can_stop_anywhere(self):
        t = self.ready()
        tip = self.sh(t, "git", "rev-parse", "HEAD")

        def end(said, code):
            self.assertEqual([p["headRefOid"] for p in self.now()["pulls"]], [tip], said)
            self.assertEqual(code, 0, said)

        self.stops("open", t, "own", "Title", self.text, end=end)


if __name__ == "__main__":
    unittest.main()
