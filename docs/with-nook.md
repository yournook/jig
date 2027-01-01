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

## Pushing what passed in nook

nook pushes a task by itself once it has passed: its gates passed and nothing needs a person, or you approved it. jig's hook refuses that push, because `jig ship` hasn't checked the commit. If nook's judgment should be enough for the tasks that you start in nook itself, set this in `jig.toml` and run `jig allow`:

```toml
[pull_request]
passed_in_nook = true
```

The hook then asks nook, and lets a commit through if all of this is true:

- an open task has this branch, and the branch is pushed under the same name,
- the task is `passed`, so it isn't waiting for your approval,
- nook's checks ran on exactly this commit,
- nook isn't holding the task back because an earlier task that it builds on has changed,
- the task isn't one of jig's: `jig start` didn't start it, and jig's agent didn't work on it,
- it isn't the base branch.

**A task of jig's still needs `jig ship`,** even if it has passed or you approved it in nook. Otherwise nook would push it before its review and evidence are there. That holds for every task from `jig start`, and for every task in which jig's agent (`agent.name`) did a run, whoever started it, because that agent works by jig's rules. A task of another agent that you only named with `jig claim` isn't one of jig's.

If the hook refuses a push, it says why. It also refuses if nook isn't in the `PATH`, fails, or doesn't answer within 10 seconds. nook pushes with the `PATH` of your login shell. If only `.zshrc` adds the folder of `nook`, the hook doesn't find it, so add it in `.zprofile`.

A push that is let through this way skips jig's review, evidence, and checks. Once such a task has passed, `jig next` doesn't ask for them either. It tells you if nook couldn't push the task or needs you. See [Safety and limits](safety.md#commands-that-act-for-you).

## Without nook

Only `start` and `ship` need nook. Without it, they tell you which command to use instead. No other command mentions nook.

If nook is installed but doesn't answer, jig refuses to go on, because it could miss work that is under way there. If nook answers that it doesn't know the project, jig works as if nook weren't installed.
