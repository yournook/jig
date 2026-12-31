"""A temporary copy of a worktree in which some files are as they were. Git knows nothing of it, and the
worktree stays as it is."""

import contextlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .run import Refused

NAME = "jig-copy-"


@contextlib.contextmanager
def copy(git, files, share=()):
    """A folder with everything of the commit at which the work began, but with `files` as they are now.
    What `share` names is there as a link."""
    _sweep()
    with tempfile.TemporaryDirectory(prefix=f"{NAME}{os.getpid()}-", ignore_cleanup_errors=True) as top:
        folder = Path(os.path.realpath(top), git.folder.name)
        folder.mkdir()
        # An index of its own, so that nothing is written into the repository. `git archive` would leave out
        # what `export-ignore` names, and that is often the tests.
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(top, "index"))}
        for args in (["read-tree", git.fork()], ["checkout-index", "--all", "--quiet", f"--prefix={folder}/"]):
            done = subprocess.run(
                ["git", "-C", git.folder, *args], env=env, capture_output=True, text=True, errors="replace"
            )
            if done.returncode:
                raise Refused(f"git {args[0]} failed: {done.stderr.strip()[-300:]}")
        # First all that is old, because a folder can have become a file, and a file a folder.
        for f in files:
            _remove(folder / f)
        for f in files:
            new = git.folder / f
            if new.is_file() or new.is_symlink():
                (folder / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(new, folder / f, follow_symlinks=False)
        for name in share:
            _share(git.folder / name, folder / name, git.folder.resolve(), folder)
        yield folder


def _remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.is_symlink() or path.is_file():
        path.unlink()


def _share(source, target, tree, folder):
    """Puts a link to `source` at `target`. The folder of a submodule is there already, and empty.

    Installed packages can have links back to packages of the project, such as `node_modules/core` to
    `packages/core`. Those have to lead to the code in the copy, so each entry of such a folder gets its own link."""
    if not source.exists() or target.is_symlink() or target.exists() and (target.is_file() or any(target.iterdir())):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.rmdir()
    if not source.is_dir():
        target.symlink_to(source)
        return
    shared = source.resolve()

    def link(entry, to):
        real = entry.resolve()
        if entry.is_symlink() and tree in real.parents and shared != real and shared not in real.parents:
            to.symlink_to(folder / real.relative_to(tree))
        elif entry.is_dir() and not entry.is_symlink() and entry.name.startswith("@"):
            # npm puts the packages of one owner into such a folder.
            to.mkdir()
            for one in entry.iterdir():
                link(one, to / one.name)
        else:
            to.symlink_to(entry)

    target.mkdir()
    for entry in source.iterdir():
        link(entry, target / entry.name)


def _sweep():
    """Removes the copies of a jig that was killed. They can be as large as a build."""
    for old in Path(tempfile.gettempdir()).glob(f"{NAME}*-*"):
        number = old.name[len(NAME) :].split("-")[0]
        try:
            os.kill(int(number), 0)
        except (ProcessLookupError, ValueError):
            shutil.rmtree(old, ignore_errors=True)
        except PermissionError:
            pass  # That of another person
