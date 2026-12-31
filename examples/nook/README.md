# Example: developing nook

These are the settings used to develop nook itself with jig. They show what a larger project can configure.

| Copy | To | What it is |
|---|---|---|
| `jig.toml` | the root of the clone | the project's settings |
| `jig/` | `.jig/` in the clone | the project goals, the instructions for agents, and the scripts for evidence and `[test]` |

```sh
cp jig.toml CLONE/ && cp -R jig CLONE/.jig
```

jig reads them from the clone, so you don't have to commit them. To keep them out of `git status`, add `/jig.toml` and `/.jig/` to `.git/info/exclude`.

## The evidence

`jig evidence mutants DIR` runs nook's `scripts/mutants.py` on your machine. It puts all mutants of the change into one build and tries each with the tests that reach it.

`.jig/cloud.py` runs all tests of a commit in Claude Code cloud sessions, which run Linux. It pushes the commit to a `try-*` branch, which `free_branches` allows.

```sh
python3 .jig/cloud.py start DIR 625 1
# write the last message of each session to a file, word for word
jig evidence tests DIR -- tests.txt
```

- It refuses a result that is unfinished, incomplete, or has a failure.
- If only tests were added since, `jig evidence tests DIR -- tests.txt --tests 'test(/name/)'` runs only those, on your machine.
- `python3 .jig/cloud.py clean 625` deletes the branches after the merge and names the sessions you can delete.
