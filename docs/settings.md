# Settings

`jig.toml` sits at the root of the repository and applies to everyone who works on the project. `jig init` writes [a version that explains every key](../templates/jig.toml) and [a draft of the project goals](../templates/goals.md). An unknown key is an error.

| Key | Meaning | Default |
|---|---|---|
| `base` | the branch that work is merged into | that of `origin` |
| `tests` | patterns for test files | common names |
| `work.max_tasks`, `work.max_agents` | how many nook tasks, and agents of `jig work`, may be open at once | 3 and 3 |
| `work.min_free_gb` | the free disk space that new work needs | 10 |
| `work.worktrees` | where `jig work` puts its worktrees | `../NAME.worktrees` |
| `work.max_files` | how many files a claimed folder may have | 30 |
| `work.too_wide` | paths that nobody may claim as a whole | none |
| `work.require_milestone` | whether issues and pull requests need a milestone | `false` |
| `work.goal_label` | a label that a tracking issue must have | none |
| `agent.name` | the name of the agent in `~/.nook/nook.toml` | `jig-NAME` |
| `agent.instructions` | a file with instructions for all agents of the project | none |
| `agent.tools` | additional tools for the agent of a nook task | none |
| `agent.timeout` | how long a run may take | that of your agent |
| `pull_request.auto_merge` | `true`, or a list of milestones | `false` |
| `pull_request.merge_method` | `merge`, `squash`, or `rebase` | `merge` |
| `pull_request.conflicts` | whose open pull requests block your work: `mine`, `all`, or `none`. Others are only mentioned | `mine` |
| `pull_request.free_branches` | branches that the hook always lets you push | none |
| `pull_request.passed_in_nook` | whether the hook also lets through a nook task that has passed, unless `jig start` started it or jig's agent worked on it. See [With nook](with-nook.md#pushing-what-passed-in-nook) | `false` |
| `pull_request.correction_lines` | how many lines outside of tests may be corrected after the last round of a review | 100 |
| `ci.ignore` | names of jobs that don't count. `*` is allowed | none |
| `[test]` | `command`: gets files as arguments, runs the tests that belong to them, and exits with 0 if they pass. `only`: files that need a test. `share`: what to link into the copy with the old code. `not_built` and `no_tests`: output that means a test didn't start, or that there was none. `timeout` | none. `jig step` then runs no tests |
| `[[queue]]` | `name`, `slots`: how many heavy commands of a kind may run at once | `build` and `measure`, depending on cores and memory |
| `[[check]]` | `name`, `command`, `only`, `if_added`, `timeout`, `kinds`, `not_kinds` | the gates in `nook.toml`, if there is one |
| `[[evidence]]` | `name`, `belongs_to`, `command`, `only`, `how`, `timeout`, `person`, `kinds`, `not_kinds` | a note named `review` |
| `[[forbid]]` | `pattern` or `files`, `reason`, `only`, `in`, `refuse`, `kinds`, `not_kinds` | none |

- **Patterns** for files work as in nook: `*` stays within a folder, `**` crosses folders, and the name of a folder means everything in it. All other patterns are Python regular expressions that are matched against one added line or a whole message. `^` and `$` match at the start and end of each line.
- **A line that only moved** doesn't count for the `pattern` of a `[[forbid]]`, if it was forbidden in its old place too.
- **Without a `[[check]]`,** jig uses the gates in `nook.toml` as checks. It leaves out gates that use one of nook's variables, such as `$NOOK_DIFF`, because only nook can run them.
- **`kinds`** limits an entry to certain kinds of work. The kind is the one given to `start`, `work`, or `claim`. If none was given, entries with `kinds` don't apply.
- **`not_kinds`** is the opposite: the entry applies to everything except these kinds, and also if no kind was given. For example, `not_kinds = ["release"]` on a `[[forbid]]` lets only a release change the version number.
- **`belongs_to`** says when evidence goes out of date. With `"patch"`, that happens when the change itself is different. Merging the base branch doesn't matter. With `"commit"`, it happens with every new commit, because the base branch can break a change from a distance. With `"files"`, it happens when the change does something else to the files in `only`.
- **Settings are read from your clone,** never from the branch being checked. A change to `jig.toml` takes effect once it is in the clone.

Your personal settings are in `~/.config/jig/config.toml`: the language the lead uses with you, a file with your own rules, the program and model for agents, and text you never want in a commit. `jig init --person` writes the file. [`examples/person`](../examples/person) shows one that is filled in.

## Project goals

`.jig/goals.md` lists what matters in the project, most important first, and says for each goal how you can see that it is met. Every agent gets this list, and `jig goal` shows it to the lead. If the order of the goals settles a question, the lead doesn't have to ask you.

```md
# What counts

1. **Nobody loses their data.**
   Seen by: a test stops the program at every step, and everything is there afterwards.
2. **The first page is there at once.**
   Seen by: under a second on an old phone.

Not a goal: many settings.
```

The file may have at most 40 lines and 4000 characters, and every goal needs a `Seen by:`. As long as a `<...>` from the draft is left in it, agents aren't told about it. Comments in `<!-- -->` are only for people who edit the file. After a change, run `jig allow` and `jig install` again.

## Evidence from another machine

The command for a piece of evidence can run anywhere. It gets the commit in `JIG_COMMIT` and has to exit with 0. jig keeps the last line it prints.

```toml
[pull_request]
free_branches = ["try-*"]

[[evidence]]
name = "tests-on-linux"
belongs_to = "commit"
command = '''
git push -q origin "$JIG_COMMIT:refs/heads/try-$JIG_COMMIT" &&
ssh builder "cd app && git fetch -q && git checkout -q $JIG_COMMIT && make test"
'''
```

The command also gets these variables:

| Variable | Value |
|---|---|
| `JIG_BASE` | the commit where the work left the base branch |
| `JIG_BRANCH` | the branch |
| `JIG_CLONE` | the clone |
| `JIG_STATE` | a folder where the command can keep things |
| `JIG_CALLED_FROM` | the folder where you called jig |

[`examples/small`](../examples/small) has settings for a small project in any language. [`examples/nook`](../examples/nook) is much larger. It has the settings used to develop nook, with tests in Claude Code cloud sessions and mutation tests.
