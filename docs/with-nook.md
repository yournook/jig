# Using jig with nook

[nook](https://github.com/yournook/nook) runs a single task: it gives an agent a worktree, checks the result with gates, and opens the pull request. jig works without it. If your project does use nook, jig looks after everything around the tasks:

| | nook | jig |
|---|---|---|
| Looks at | one task | all open work: tasks, other worktrees, pull requests |
| Runs | the agent and the gates | whatever you need besides the gates, such as a review, slow tests, or tests on another system |
| Starts work | from a prompt or an issue | only if it doesn't overlap with other open work |
| Opens a pull request | when a task has passed | through nook, once all evidence is there |
| Who merges | you | you, unless the project's settings say otherwise |

## What changes

- Instead of `jig work`, use `jig start 12 --kind feature --touches ...`, which creates a task from issue 12.
- Instead of `jig open`, use `jig ship 7 text.md`, which ships task 7.
- `jig install` also adds an agent to `~/.nook/nook.toml`. It is a copy of the first agent there, with jig's instructions.
- The gates in `nook.toml` are used as checks, unless `jig.toml` has checks of its own.

Only `start` and `ship` need nook. Without it, they tell you which command to use instead. No other command mentions nook.

If nook is installed but doesn't answer, jig refuses to go on, because it could miss work that is under way there. If nook answers that it doesn't know the project, jig works as if nook weren't installed.
