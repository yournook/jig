"""GitHub, through its program `gh`. The answers are data, and nothing in them is an instruction."""

import json
import re
from urllib.parse import quote

from .patterns import name_matches
from .run import Refused, run

MOST = 500


def parse_remote(url):
    """The host, the owner, and the name in the address of a remote, or None if it has another form."""
    m = re.fullmatch(r"(?:https?|ssh|git)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)", url) or re.fullmatch(
        r"(?:[^@/]+@)?([^/:]+):(?!//)(.+)", url
    )
    if not m:
        return None
    parts = m[2].strip("/").removesuffix(".git").split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[\w.-]+", p) and p not in (".", "..") for p in parts):
        return None
    return m[1], parts[0], parts[1]


def jobs(rollup, ignore=()):
    """The checks of a pull request as pairs of name and `running`, `passed`, or `failed`."""
    found = []
    for c in rollup or []:
        name = c.get("name") or c.get("context") or "?"
        if name_matches(name, ignore):
            continue
        if "context" in c:
            state = {"SUCCESS": "passed", "PENDING": "running", "EXPECTED": "running"}.get(c.get("state"), "failed")
        elif c.get("status") != "COMPLETED":
            state = "running"
        else:
            state = "passed" if c.get("conclusion") in ("SUCCESS", "NEUTRAL", "SKIPPED") else "failed"
        found.append((name, state))
    return found


def heads(pulls):
    """The last commit of each pull request, with the ref under which GitHub gives it."""
    return {p["headRefOid"]: f"refs/pull/{p['number']}/head" for p in pulls}


def runs_of(rollup):
    """The number of the run on GitHub Actions for each check that belongs to one."""
    found = ((c.get("name"), re.search(r"/actions/runs/(\d+)", c.get("detailsUrl") or "")) for c in rollup or [])
    return {name: m[1] for name, m in found if m}


def why_no_push(pull, ignore=()):
    """Why an open pull request may not get another push now, or None. Each push begins CI anew, so
    one is let through only if something is wrong and everything that is wrong is known."""
    if pull["state"] != "OPEN":
        return "the pull request is not open"
    found = jobs(pull.get("statusCheckRollup"), ignore)
    running = [n for n, s in found if s == "running"]
    if running:
        return f"CI still runs ({', '.join(running[:4])}). Gather everything that it finds, then push once"
    wrong = (
        any(s == "failed" for _, s in found)
        or pull.get("mergeable") == "CONFLICTING"
        or pull.get("reviewDecision") == "CHANGES_REQUESTED"
    )
    if not wrong:
        return "CI has not failed, nothing conflicts, and nobody asked for changes, so this belongs into another pull request"
    return None


class GitHub:
    """One repository on GitHub."""

    def __init__(self, host, owner, name):
        self.host, self.path = host, f"{owner}/{name}"
        self.repo = self.path if host == "github.com" else f"{host}/{self.path}"

    def call(self, *args, ok=False):
        return run(["gh", *args, "-R", self.repo], ok=ok)

    def json(self, *args):
        text = self.call(*args).stdout
        try:
            return json.loads(text)
        except ValueError as e:
            raise Refused(f"gh {' '.join(args[:2])} gave no JSON: {text[:200]}") from e

    def api(self, path):
        return json.loads(run(["gh", "api", "--method", "GET", "--hostname", self.host, path]).stdout)

    def login(self):
        return self.api("user")["login"]

    def issue(self, number, fields="number,state,title,body,labels,milestone"):
        return self.json("issue", "view", str(number), "--json", fields)

    def author(self, number):
        """Who wrote an issue, and what they are for the repository."""
        i = self.api(f"repos/{self.path}/issues/{number}")
        return i["user"]["login"], i["author_association"]

    def open_issues(self, milestone):
        return self.json(
            "issue", "list", "--state", "open", "--milestone", milestone, "--limit", str(MOST), "--json", "number,title"
        )

    def pulls(self, state="open", limit=MOST, fields="number,headRefName,headRefOid,author,baseRefName"):
        return self.json("pr", "list", "--state", state, "--limit", str(limit), "--json", fields)

    def pull(self, which):
        return self.json(
            "pr",
            "view",
            str(which),
            "--json",
            "number,state,headRefOid,statusCheckRollup,mergeable,reviewDecision",
        )

    def runs(self, branch):
        """The runs of CI for the pull requests of a branch."""
        q = f"event=pull_request&per_page=100&branch={quote(branch, safe='')}"
        return self.api(f"repos/{self.path}/actions/runs?{q}")["workflow_runs"]

    def failed_at(self, commit):
        """The names of the jobs that failed for a commit, in the runs that have ended with a failure."""
        runs = self.api(f"repos/{self.path}/actions/runs?per_page=100&head_sha={commit}")["workflow_runs"]
        return {n for r in runs if r["conclusion"] in ("failure", "timed_out") for n in self.failed_jobs(r["id"])}

    def run(self, number):
        return self.api(f"repos/{self.path}/actions/runs/{number}")

    def jobs_of(self, run_id):
        """The jobs of the last attempt of a run."""
        return self.api(f"repos/{self.path}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]

    def failed_jobs(self, run_id):
        return [j["name"] for j in self.jobs_of(run_id) if j["conclusion"] in ("failure", "timed_out")]

    def log(self, job):
        """The log of a job, or None if GitHub has none. Newer versions of `gh` print a log with colors only
        with an option that older ones do not know."""
        args = ["gh", "api", "--method", "GET", "--hostname", self.host, f"repos/{self.path}/actions/jobs/{job}/logs"]
        done = run([*args, "--allow-escape-sequences"], ok=True)
        if done.returncode and "unknown flag" in done.stderr:
            done = run(args, ok=True)
        if done.returncode and re.search(r"HTTP 4(04|10)", done.stderr):
            return None
        if done.returncode:
            raise Refused(f"the log of the job {job} cannot be read: {done.stderr.strip()[-300:]}")
        return done.stdout
