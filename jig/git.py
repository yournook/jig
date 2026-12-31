"""Git, for one working tree."""

import hashlib
import re
import shutil
from functools import lru_cache
from pathlib import Path

from .patterns import matches
from .run import Refused, run

ZERO = re.compile(r"0+")


class Git:
    """The working tree in `folder`. `base` is the branch into which its work goes."""

    def __init__(self, folder, base="main"):
        self.folder, self.base = Path(folder), base
        self.upstream = f"origin/{base}"

    def call(self, *args, ok=False, stdin=None, env=None):
        return run(["git", "-C", self.folder, *args], ok=ok, stdin=stdin, env=env)

    def out(self, *args):
        return self.call(*args).stdout.strip()

    def yes(self, *args):
        """Whether a question to Git is answered with yes. Anything but yes and no is a refusal."""
        done = self.call(*args, ok=True)
        if done.returncode > 1:
            raise Refused(f"git {args[0]} failed: {done.stderr.strip()[-300:]}")
        return done.returncode == 0

    def head(self):
        return self.out("rev-parse", "HEAD")

    def branch(self):
        """The branch that is checked out, or an empty text."""
        return self.out("branch", "--show-current")

    def clean(self):
        return not self.out("status", "--porcelain")

    def fetch(self):
        self.call("fetch", "-q", "origin")

    def exists(self, ref):
        return self.call("rev-parse", "-q", "--verify", f"{ref}^{{commit}}", ok=True).returncode == 0

    def bring(self, refs):
        """Fetches commits that only GitHub has, given as a dictionary of commit and ref, and returns what is
        wrong with each that is not here afterwards. It moves no branch."""
        gone = [c for c in refs if not self.exists(c)]
        if len(gone) > 1:
            # All at once. If one of them is no more, Git gives none, and then each is asked for alone.
            self.call("fetch", "-q", "origin", *(refs[c] for c in gone), ok=True)
            gone = [c for c in gone if not self.exists(c)]
        wrong = {}
        for commit in gone:
            done = self.call("fetch", "-q", "origin", refs[commit], ok=True)
            if done.returncode:
                wrong[commit] = f"it could not be fetched: {done.stderr.strip()[-200:]}"
            elif not self.exists(commit):
                wrong[commit] = f"GitHub has another commit at {refs[commit]} by now"
        return wrong

    def ancestor(self, old, new):
        return self.yes("merge-base", "--is-ancestor", old, new)

    def fork(self):
        """The commit at which the work of this tree left the base branch. In the middle of a merge, what the
        other side brings counts already. Otherwise it would look as if the work here had changed it."""
        found = self.out("merge-base", self.upstream, "HEAD")
        if self.exists("MERGE_HEAD"):
            other = self.out("merge-base", self.upstream, "MERGE_HEAD")
            if self.ancestor(found, other):
                return other
        return found

    def _names(self, *args):
        return {x for x in self.call(*args, "-z").stdout.split("\0") if x}

    def committed_files(self):
        """The files that the commits here change, with both names of a file that was moved."""
        return self._names("diff", "--no-renames", "--name-only", f"{self.upstream}...HEAD")

    def tracked(self, ref=""):
        """All files of a commit, or of the base branch."""
        return self.call("ls-tree", "-r", "-z", "--name-only", ref or self.upstream).stdout.split("\0")[:-1]

    def untracked(self):
        return self._names("ls-files", "--others", "--exclude-standard")

    def uncommitted(self):
        return self._names("diff", "--no-renames", "--name-only", "HEAD") | self.untracked()

    def touched(self):
        """The same with what is not committed yet."""
        return self._names("diff", "--no-renames", "--name-only", self.fork()) | self.untracked()

    def _patch(self, *args):
        return self.call(
            "-c",
            "core.quotePath=false",
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--no-renames",
            "-U0",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            *args,
        ).stdout

    def added(self, uncommitted=False):
        """The lines that were added, for each file."""
        if not uncommitted:
            return added_lines(self._patch(f"{self.upstream}...HEAD"))
        lines = added_lines(self._patch(self.fork()))
        for name in self.untracked():
            path = self.folder / name
            if path.is_file() and not path.is_symlink():
                lines[name] = path.read_text(errors="replace").splitlines()
        return lines

    def gone(self, uncommitted=False):
        """The lines that were removed, for each file."""
        # Turned around, a patch adds what was removed. Git turns the prefixes around too.
        back = ("-R", "--src-prefix=b/", "--dst-prefix=a/")
        return added_lines(self._patch(*back, self.fork() if uncommitted else f"{self.upstream}...HEAD"))

    def patch_id(self):
        """The identity of the change without its commits, or None if it changes nothing. It stays
        the same if only the base branch was merged in and the lines around the change are as before."""
        return _patch_id(self.folder, self.out("merge-base", self.upstream, "HEAD"), self.head())

    def files_id(self, files):
        """The identity of what these files are now, also of those that are gone."""
        there = self.call("ls-tree", "-r", "-z", "--full-tree", "HEAD", "--", *sorted(files)).stdout if files else ""
        return hashlib.sha256("\0".join([*sorted(files), there]).encode()).hexdigest()[:16]

    def messages(self):
        """The commits of the work with their messages, without the merges."""
        text = self.out("log", "--no-merges", "--format=%h %B%x00", f"{self.upstream}..HEAD")
        return [tuple(m.strip().partition(" ")[::2]) for m in text.split("\0") if m.strip()]

    def conflicts(self, commit, ours="HEAD", env=None):
        """The files in which a commit conflicts with another one. It changes no branch and no file."""
        args = ("--write-tree", "--name-only", "--no-messages", ours, commit)
        done = self.call("merge-tree", *args, ok=True, env=env)
        if done.returncode > 1:
            raise Refused(done.stderr.strip()[:200])
        return done.stdout.split("\n")[1:-1] if done.returncode else []

    def apart(self, store):
        """An environment in which Git writes new objects into the folder `store` and not into the repository."""
        store = Path(store)
        (store / "objects").mkdir(exist_ok=True)
        return {
            "GIT_OBJECT_DIRECTORY": str(store / "objects"),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": self.out(
                "rev-parse", "--path-format=absolute", "--git-path", "objects"
            ),
            "GIT_OPTIONAL_LOCKS": "0",
        }

    def as_it_is(self, store):
        """A commit with the files as they are now, also what is not committed. It works on a copy of the
        index and in `store`, so the worktree, its index, and its branch stay as they are."""
        index = Path(store, "index")
        index.unlink(missing_ok=True)
        real = Path(self.out("rev-parse", "--path-format=absolute", "--git-path", "index"))
        if real.exists():
            shutil.copyfile(real, index)
        env = {**self.apart(store), "GIT_INDEX_FILE": str(index)}
        self.call("add", "-A", env=env)
        tree = self.call("write-tree", env=env).stdout.strip()
        if tree == self.out("rev-parse", "HEAD^{tree}") and not self.exists("MERGE_HEAD"):
            return self.head()
        parents = [x for p in ("HEAD", "MERGE_HEAD") if self.exists(p) for x in ("-p", p)]
        who = {f"GIT_{x}_{y}": "jig" for x in ("AUTHOR", "COMMITTER") for y in ("NAME", "EMAIL")}
        return self.call("commit-tree", tree, *parents, "-m", "now", env={**env, **who}).stdout.strip()

    def lines_since(self, commit):
        """How many lines the work here has changed in each file since a commit, without what came from the
        base branch. Of a merge, only what a person made of it counts. Each commit counts for itself."""
        args = ("--remerge-diff", "--no-renames", "--numstat", "--format=", "-z")
        text = self.call("log", *args, f"{commit}..HEAD", "--not", self.upstream).stdout
        found = {}
        for added, gone, name in re.findall(r"(\d+|-)\t(\d+|-)\t([^\0]+)\0", text):
            # Git counts no lines in a file that is no text.
            found[name] = found.get(name, 0) + (1 if added == "-" else int(added) + int(gone))
        return found

    def containing(self, text):
        """The files in HEAD that have this text."""
        done = self.call("grep", "-z", "-l", "-F", "-e", text, "HEAD", ok=True)
        if done.returncode > 1:
            raise Refused(f"git grep failed: {done.stderr.strip()[-300:]}")
        return {x.removeprefix("HEAD:") for x in done.stdout.split("\0") if x}

    def places(self, words, touches):
        """Where one of these words is, inside of what the work may change: the files with it in their name, and
        FILE:LINE:TEXT for the first files with it in their text. It looks at the files as they are now."""
        if not words:
            return []
        files = [
            f
            for f in self._names("ls-files", "--cached", "--others", "--exclude-standard")
            if (self.folder / f).is_file()
        ]
        whole = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, words))})(?!\w)")
        found = sorted(f"{f}: the name of the file" for f in files if whole.search(f) and matches(f, touches))
        texts = sorted(f for f in self.with_words(words, "--untracked") if matches(f, touches))
        if texts:
            args = [x for w in words for x in ("-e", w)]
            shown = [f":(literal,top){f}" for f in texts[:20]]
            found += self.call("grep", "-n", "-I", "-w", "-F", "--untracked", *args, "--", *shown).stdout.splitlines()
        return found + texts[20:]

    def with_words(self, words, *where):
        """The files that have one of these words, in the worktree with `--untracked`, or in a commit."""
        args = [x for w in words for x in ("-e", w)]
        done = self.call("grep", "-l", "-z", "-I", "-w", "-F", *args, *where, ok=True)
        if done.returncode > 1:
            raise Refused(f"git grep failed: {done.stderr.strip()[-300:]}")
        return {f.split(":", 1)[1] if where[0] != "--untracked" else f for f in done.stdout.split("\0") if f}

    def worktrees(self):
        """The folder of each branch that is checked out somewhere in this repository."""
        found = {}
        for block in self.out("worktree", "list", "--porcelain").split("\n\n"):
            lines = {key: value for key, _, value in (line.partition(" ") for line in block.splitlines())}
            if lines.get("branch", "").startswith("refs/heads/"):
                found[lines["branch"][11:]] = Path(lines["worktree"])
        return found


@lru_cache(maxsize=256)
def _patch_id(folder, old, new):
    """The identity of the change between two commits. It is asked for again and again, and commits never change."""
    diff = run(["git", "-C", folder, "diff", "--no-ext-diff", "--no-color", "--binary", old, new]).stdout
    done = run(["git", "patch-id", "--verbatim"], stdin=diff)
    return done.stdout.split()[0] if done.stdout.strip() else None


def added_lines(patch):
    """The added lines of each file in a patch without context. The numbers in the heads of the parts
    say what is text, so a line that only looks like the name of a file is not taken for one."""
    found, name, old, new = {}, None, 0, 0
    for line in patch.split("\n"):
        if old or new:
            if line.startswith("-"):
                old -= 1
            elif line.startswith("+"):
                new -= 1
                if name:
                    found[name].append(line[1:])
            continue
        if line.startswith("+++ "):
            name = line[6:].rstrip("\t") if line.startswith("+++ b/") else None
            if name:
                found[name] = []
        elif m := re.match(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", line):
            old, new = (1 if n is None else int(n) for n in m.groups())
    return found


def deletes(commit):
    """Whether the commit in a line of the hook `pre-push` stands for the removal of a branch."""
    return bool(ZERO.fullmatch(commit))
