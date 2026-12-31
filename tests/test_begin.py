"""What `start`, `work`, and `claim` refuse, with a case that is let through for each."""

from world import World

PLAIN = "check = []\n"


class Start(World):
    settings = PLAIN + "[work]\nmax_tasks = 2\nmin_free_gb = 0\nrequire_milestone = true\ntoo_wide = ['docs']\n"

    def setUp(self):
        super().setUp()
        self.lets("install")

    def start(self, *more, issue=12, path="app/add.py"):
        return ("start", issue, "--kind", "feature", "--touches", path, "--dry-run", *more)

    def test_the_issue(self):
        self.lets(*self.start(), says="it could start")
        self.assertEqual(self.calls("nook", "run"), [])
        self.issue(12, state="CLOSED")
        self.refuses(*self.start(), says="the issue is closed")
        self.issue(12, milestone=None)
        self.refuses(*self.start(), says="no milestone")
        self.issue(12, who="CONTRIBUTOR")
        self.refuses(*self.start(), says="somebody wrote the issue")
        self.lets(*self.start("--read"))

    def test_the_kind_and_the_paths(self):
        self.assertEqual(self.jig("start", 12, "--kind", "magic", "--touches", "app/add.py")[0], 2)
        self.refuses(*self.start(path="docs"), says="too wide")
        self.refuses(*self.start(path="lib/x.py"), says="is not in the repository")
        self.lets(*self.start(path="docs/a.md"))

    def test_the_number_of_tasks_and_an_overlap(self):
        for n in (13, 14):
            self.issue(n)
        self.lets(*[a for a in self.start() if a != "--dry-run"])
        self.refuses(*self.start(issue=13), says="NOT STARTED: task 1 (running) changes app/add.py too")
        self.refuses(*self.start(path="app/sub.py"), says="NOT STARTED: task 1 works on #12 already")
        self.lets(*self.start("--after", 1, issue=13))
        self.lets(*self.start(issue=13, path="app/sub.py"))
        # What a task changes counts too, and not only what it said.
        self.write(self.now()["tasks"][0]["worktree"], {"web/a.js": "c\n"})
        self.refuses(*self.start(issue=13, path="web/a.js"), says="task 1 (running) changes web/a.js too")
        self.lets(*[a for a in self.start(issue=13, path="app/sub.py") if a != "--dry-run"])
        self.refuses(*self.start(issue=14, path="docs/a.md"), says="at most 2 tasks may be open")
        self.lets(*self.start("--after", 2, issue=14, path="docs/a.md"))
        self.finish_task(2, "passed")
        self.lets(*self.start(issue=14, path="docs/a.md"))

    def test_an_overlap_with_a_pull_request(self):
        self.pull("x", files=["app/add.py"], who="you")
        self.lets(*self.start(), says="NOTE: #" + "100 changes app/add.py too")
        self.pull("y", files=["app/add.py"])
        self.refuses(*self.start(), says="#" + "101 changes app/add.py too")

    def test_the_agent_the_disk_and_the_stop(self):
        self.lets("stop")
        self.refuses(*self.start(), says="a person has stopped new work")
        self.lets("stop", "--off")
        self.lets(*self.start())
        file = self.home / ".nook" / "nook.toml"
        text = file.read_text()
        file.write_text(text.replace("## Rules", "## Rule"))
        self.refuses(*self.start(), says="is missing or old: jig install")
        self.lets(*self.start("--agent", "claude"))
        file.write_text(text)
        (self.clone / "jig.toml").write_text(self.settings.replace("min_free_gb = 0", "min_free_gb = 9999999"))
        self.allow()
        self.refuses(*self.start(), says="GB are free")

    def test_nook_that_does_not_answer_is_not_no_tasks(self):
        with self.change() as w:
            w["tasks"] = None
        self.refuses(*self.start(), says="nook status --json failed")
        with self.change() as w:
            w["tasks"] = [
                {
                    "id": 1,
                    "branch": "t",
                    "new": 1,
                    "state": "running",
                    "commit": None,
                    "worktree": None,
                    "prompt": "",
                    "issue": None,
                    "pull_request": None,
                    "checks": [],
                }
            ]
        self.lets(*self.start(), "--dry-run")
        # The JSON of another nook, without a field that jig reads.
        (self.top / "bin" / "nook").write_text(
            '#!/bin/sh\necho \'{"version": 2, "tasks": [{"id": 1, "branch": "t"}]}\'\n'
        )
        self.refuses(*self.start(), says="has no state in a task, so this jig does not fit this nook")


class Work(World):
    settings = PLAIN + "[work]\nmax_agents = 1\nmin_free_gb = 0\n"

    def work(self, branch, path="app/add.py", *more):
        brief = self.top / "brief"
        brief.write_text("x")
        return ("work", branch, "--kind", "feature", "--touches", path, "--brief", brief, *more)

    def test_what_is_refused(self):
        self.lets(*self.work("a", "app/add.py", "--dry-run"), says="it could begin")
        self.assertFalse((self.top / "code" / "app.worktrees").exists())
        self.lets(*self.work("a"))
        self.refuses(*self.work("a", "app/sub.py"), says="a is there already")
        self.refuses(*self.work("b", "app/sub.py"), says="at most 1 agents may work at once")
        self.refuses(*self.work("b", "app/sub.py", "--onto", "nothing"), says="nothing is not there")
        self.refuses(*self.work("../b", "app/sub.py"), says="failed")

    def test_claims(self):
        base = self.top / "code" / "app.worktrees" / "base"
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", "base", str(base), "origin/main")
        self.lets("claim", "base", "--touches", "app/add.py", "app/sub.py", says="claimed")
        self.lets("claim", "base", "--touches", "app/add.py", "app/sub.py")
        self.refuses(
            "claim", "other", "--touches", "app/sub.py", says="NOT CLAIMED: the worktree base changes app/sub.py too"
        )
        self.refuses(*self.work("part", "app/sub.py"), says="NOT MADE: the worktree base")
        self.lets(*self.work("part", "app/sub.py", "--onto", "base"))

    def test_the_hook_for_commits(self):
        self.lets("install")
        tree = self.top / "code" / "app.worktrees" / "own"
        self.sh(self.clone, "git", "worktree", "add", "-q", "-b", "own", str(tree), "origin/main")
        self.write(tree, {"app/add.py": "x = 1\n"})
        commit = ("git", "commit", "-qam", "x")
        self.assertIn("NOT COMMITTED: nobody said what own changes", self.sh(tree, *commit, ok=True).stderr)
        self.lets("claim", "own", "--touches", "app/add.py")
        self.sh(tree, *commit)
        # Elsewhere, and for a person, it says nothing.
        self.write(tree, {"app/add.py": "x = 2\n"})
        (self.home / ".local/state/jig/github.com/acme/app/claims/own.json").unlink()
        self.sh(tree, *commit, env={"JIG_BY_HAND": "1"})
        self.write(self.clone, {"app/add.py": "x = 3\n"})
        self.sh(self.clone, *commit)
