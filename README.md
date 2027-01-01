# jig

**Lead several coding agents on one repository, from an issue to a merged pull request.**

Coding agents forget instructions, say they are done when they aren't, and start editing a file that another agent is already changing. jig is a command line program that checks. It looks at the files, the tests, Git, and GitHub, names the next step, and refuses to go on with work that isn't ready.

```
$ jig next
NOW      issue-12: this is not on record yet. Do all of it at once, and answer together
         jig review ../app.worktrees/issue-12 FILE, round 1 of 2
NOW      the project: a place is free, and #13 can begin: Show the size of a file
         jig work issue-13 --issue 13 --kind feature --touches src/size
PERSON   #98: #98 can be merged
         gh pr view 98 --web
WAIT     #97: CI runs for #97
```

It works with any programming language and any coding agent, such as Claude Code or Codex. It is written in Python and has no dependencies outside the standard library.

> jig is new. Its commands and settings may still change.

## What it does

- **Two agents can't claim the same file.** You name the paths before the work starts. If other open work is changing them, jig won't start it.
- **New tests have to notice the change.** `jig step` guides the agent that writes the code. It also runs the new tests against the old code, where they have to fail.
- **A pull request opens once everything it needs is there.** You decide in `jig.toml` what that means: a review with an answer to every finding, checks, slow tests on another machine, your own approval of a changed screen.
- **Speed-ups come with numbers.** `jig measure` runs a command with the old and the new code in turns and tells you whether the gain is clear.
- **Corrections wait for CI.** `jig push` refuses while CI is still running, and when there is nothing to correct. Afterwards, `jig rework` shows how many rounds of CI each pull request needed, and why.
- **Heavy commands share a queue.** Builds and test suites from all your agents take turns, so they don't bring your computer to a halt.
- **Short guides cover the rest.** There are 20 "ways" for kinds of work such as a flaky test or a data migration, and playbooks for planning and leading a project.

If a program can check something, jig has a command for it. The guides are for what needs judgment.

## Two roles

| | The lead | An agent that implements |
|---|---|---|
| How many | one per project | one per piece of work, several at a time |
| Looks at | all open work, pull requests, CI | one job and the paths it may change |
| Asks | `jig next`: what comes next in the project? | `jig step`: what comes next in this job? |
| Writes to Git and GitHub | yes, through jig | no. It leaves its changes for the lead to take in |
| Reads | the skill, or `jig guide` | one file that jig writes for the job |

You talk to the lead. It splits up the work, starts the agents, has their changes reviewed, and opens the pull requests. You set the priorities, and you merge.

The agents decide what code to write. jig decides what comes next and when a step is done, and it always gives the same answer for the same state.

## Install

You need macOS or Linux, Python 3.11 or later, Git 2.38 or later, and [`gh`](https://cli.github.com), logged in. Your project has to be on GitHub.

```sh
git clone https://github.com/yournook/jig.git ~/.local/share/jig
ln -s ~/.local/share/jig/bin/jig ~/.local/bin/jig     # any folder in your PATH
```

If your agent reads skills, as Claude Code does, add a second link so it can find jig:

```sh
ln -s ~/.local/share/jig ~/.claude/skills/jig
```

With any other agent, tell it to run `jig guide` first. That prints the same text.

To update jig, run `git pull` in that folder, then `jig install` in every clone that uses it. To remove it, run `jig uninstall` in those clones and delete the folder, both links, `~/.local/state/jig`, and `~/.config/jig`.

## The first ten minutes

In the clone of your project:

```sh
jig init         # writes jig.toml with comments, and a draft of the goals. Change what does not fit
jig allow        # shows what the repository would run here, and asks you
jig install      # adds two Git hooks to this clone. Try --dry-run first
```

Next, tell jig in `jig.toml` how to run your tests. Without that, `jig step` can't check whether a new test notices anything:

```toml
[test]
command = "npx jest --findRelatedTests"   # gets the changed files as arguments

[[check]]
name = "lint"
command = "npm run lint"
```

Now tell your agent what you want: "Lead the milestone 1.2 with jig" or "Do issue 12 with jig". Or try the steps yourself once:

```sh
jig work issue-12 --issue 12 --kind feature --touches src/upload tests/upload
# start an agent with the sentence that this prints. It calls `jig step` until that says DONE
git -C DIR add -A && git -C DIR commit -m "Upload files"    # DIR is the worktree that `jig work` made
# let another agent review the change, and correct what is real
jig review DIR findings.md                       # an answer to each finding
jig check DIR                                    # says what is still missing
jig open DIR issue-12 "Upload files" text.md     # text.md is the text of the pull request
jig merged 12                                    # after you have merged it. It removes the worktree too
```

After `jig install`, Git won't push anything from this clone that jig hasn't checked, including your own work. To push anyway, use `JIG_BY_HAND=1 git push`.

## The commands

| To | |
|---|---|
| see what comes next | `next`, `plan`, `goal` |
| begin work | `work`, `claim`, `take`, `stop`, and `start` with nook |
| write the code | `step`, `ways`, `way`, `queue` |
| gather what a pull request needs | `review`, `decide`, `evidence`, `agree`, `note`, `measure`, `check` |
| open and correct a pull request | `open`, `push`, `rerun`, `merged`, and `ship` with nook |
| watch and learn | `watch`, `conflicts`, `hot`, `rework` |
| set it up | `init`, `allow`, `install`, `uninstall`, `guide`, `rules`, `test` |

`jig COMMAND --help` tells you what a command changes. Commands that start or change something have `--dry-run`. When jig asks you something, you choose from a list. When it refuses, it says why and what to do, and exits with 1.

## Documents

- [Commands](docs/commands.md): what each command does and when it refuses
- [Settings](docs/settings.md): everything in `jig.toml`, project goals, and evidence from another machine
- [Safety and limits](docs/safety.md): what runs on your computer and what jig can't prevent
- [With nook](docs/with-nook.md): for projects in [nook](https://github.com/yournook/nook), which runs and checks single tasks. jig works without it
- [Contributing](CONTRIBUTING.md): how the code is organized and tested
- [`examples/`](examples): minimal settings for any project, the settings used to develop nook, and one person's settings

**Read [Safety and limits](docs/safety.md) before you use jig on someone else's repository.** The commands in `jig.toml` run with your full permissions. jig won't run any of them until you agree with `jig allow`.

jig catches what an agent forgets. It can't contain one that sets out to get around it, because an agent with a shell can bypass every check. For anything that must never happen, use GitHub's branch protection.

## License

[Apache-2.0](LICENSE)
