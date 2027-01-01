# Commands

`jig COMMAND --help` tells you what a command changes. Commands that start or change something have `--dry-run`, and `-C DIR` runs jig as if you were in another folder. When jig refuses, it says why and what to do, and exits with 1.

`jig decide`, `jig agree`, and `jig allow` ask you something, and only in a terminal. You choose from a short list: move the mark with Up and Down and press Enter, or press the number. Esc, `q`, or Ctrl-C leaves, and nothing changes. If the terminal can't draw the list again, as with `TERM=dumb`, type the number and press Enter. With `NO_COLOR` set, the list has no bold text.

## What comes next

**`jig next [WHAT]`** gives you the next step for each piece of open work, with the reason and the command. It works this out from its records, Git, nook, and GitHub, so nobody has to keep track by hand. The same state always gives the same answer.

```
NOW      task 7: this is not on record yet. Do all of it at once, and answer together
         jig review /home/me/.nook/worktrees/task-7 FILE, round 1 of 2
         jig evidence slow-tests /home/me/.nook/worktrees/task-7
NOW      the project: a place is free, and #13 can begin: Show the size of a file
         jig start 13 --kind feature --touches src/size
PERSON   #98: #98 can be merged
         gh pr view 98 --web
WAIT     task 8: nook has it, and it is running
```

| | Whose turn |
|---|---|
| `NOW` | the lead's. Several commands can run at the same time |
| `PERSON` | yours |
| `WAIT` | nobody's |
| `UNKNOWN` | jig couldn't find out, and says why. It never guesses |

The most important line comes first: a broken base branch, then a free place, then pull requests, then whatever is nearly complete. To ask about one thing only, give WHAT: a task, a branch, `#N`, or a worktree. The command fetches from `origin` and changes nothing else.

**`jig plan [FILE]`** checks a plan and saves it. Without FILE, it shows the saved plan, and `--off` deletes it. `jig next` uses the plan to say what can start, and `jig start` refuses an issue if the plan puts it after one that is still open.

```toml
[[issue]]
number = 12
kind = "feature"
touches = ["src/upload", "tests/upload"]

[[issue]]
number = 13
kind = "refactoring"
touches = ["src/upload/parts.py"]
after = [12]
alone = true     # only for work that needs very wide paths: nothing else runs beside it
```

It refuses a plan if

- an issue isn't on GitHub or lacks a milestone that the project requires,
- a kind doesn't exist,
- a path is too wide or doesn't exist,
- issues wait for each other in a circle,
- two issues change the same place and could run at the same time.

## Starting work

**`jig start ISSUE --kind KIND --touches PATH...`** starts a nook task from a GitHub issue and gives the agent the guide for that kind of work. The paths also become the task's `--scope`. It refuses if

- the issue is closed, or has no milestone in a project that requires one,
- the author doesn't belong to the repository. The agent will do what the issue says, so read it first and then pass `--read`,
- `max_tasks` tasks are already open, unless you queue this one with `--after TASK`,
- the disk has less free space than `min_free_gb`,
- a path is too wide or doesn't exist, or other open work changes it (a task, a worktree, or a pull request),
- jig's agent in `~/.nook/nook.toml` is missing or out of date.

`--extra FILE` adds instructions, and `--agent NAME` picks another agent.

**`jig work BRANCH --kind KIND --touches PATH... [--issue N] [--brief FILE] [--onto BASE]`** makes a branch and a worktree for an agent that you or the lead start yourselves. It writes everything the agent needs to know into one file: the issue, the text of FILE, or both. It refuses for the same reasons as `start`, and also when `max_agents` agents are already at work. With `--onto`, the branch starts from BASE and is merged back into it. nook doesn't prepare this worktree, so a check that needs installed packages has to install them itself.

**`jig take BRANCH [MESSAGE]`** takes in the work of an agent that was started with `--onto BASE`. It refuses if

- a file changed that nobody had named,
- a step of `jig step` is open,
- a check fails,
- the work conflicts with BASE.

Otherwise it commits the work and merges it into BASE. Once everything has arrived there, it removes the worktree and the branch. If it is interrupted, run it again. It can't tell whether the agent is still working. The agent can't commit by itself, because the hook only lets it merge BASE.

**`jig claim BRANCH... --touches PATH...`** says what an existing worktree is going to change, and refuses an overlap. Use `--onto BASE` for branches that were made from another open branch and will be merged back into it. Then only the differences from BASE count, and they have to be within what BASE claims. You can leave out `--touches` in that case, and each branch claims what it has changed so far. Two such branches still can't change the same file. jig also recognizes from Git that an unclaimed worktree was made from another open branch, if it has all commits of that branch or that branch is claimed.

**`jig stop`** keeps `start` and `work` from starting anything until you run `jig stop --off`. Work that is already running continues.

**`jig goal [NUMBER | MILESTONE]`** shows the project's priorities, and shows or sets what the current work is for and what is left of it. That goal is optional. It can be a milestone, or an issue with a list of issues, each with `- [ ]` and its number.

### How wide a claim may be

A claimed folder may have at most 30 files (`work.max_files`). Otherwise, claiming a whole package would make everyone else wait. When jig refuses a folder, it lists the folders inside it. A single file is never too wide, and neither is a folder without subfolders, because generated files or images can only be claimed as a whole.

We tested limits on the last 250 changes of three projects: a Rust program with 3910 files, Homebrew with 3964, and a Lua plugin for an editor with 186. For each limit, every change claimed the widest folders it was allowed to. "Needless" is the share of unnecessary refusals: pairs of changes that were merged close to each other and have no file in common, but would have blocked each other.

| Largest folder | Rust: paths to name, needless | Homebrew | Lua |
|---|---|---|---|
| 10 files | 22, 11% | 4, 5% | 1, 5% |
| **30 files** | 18, 17% | 4, 6% | 1, 22% |
| 50 files | 17, 32% | 4, 8% | 1, 28% |
| 100 files | 10, 53% | 4, 16% | 1, 28% |
| half of all files | 5, 67% | 3, 73% | 1, 28% |

A limit relative to the size of the project would let a large project claim whole packages and keep a small one from claiming its only folder. With a fixed number, a project of 30 files can claim `src`.

**`--alone`** works with `start`, `work`, and `claim`. It allows paths of any width, but only while no other work is under way. Until that work ends, nothing else can start except work that will be merged back into it with `--onto`.

If the change is complete and some claimed paths didn't change, `jig check` and the pull request commands tell you, with the command that releases them. They don't refuse because of it, since a correction may still need the path.

**`--gone NAME...`** is for the kind `remove-feature`, and `start` and `work` won't start such work without it. It names words that must be gone at the end. jig looks for them as whole words in all files under `--touches` that Git doesn't ignore. If other files contain them too, such as an old changelog, jig lists those files when the work starts and leaves them alone. To change the words later, run `jig claim BRANCH --touches PATH... --gone NAME...`.

## Writing the code

**`jig step [DIR]`** names one next step and exits with 1, until it prints `DONE` and exits with 0. The agent does that step and runs the command again. jig looks at the files as they are, including uncommitted ones, and changes none of them.

```
$ jig step
NEXT, step 1 of 3: Find the cause in the code. Then write a test, in a file of its own for tests, which fits one of **/tests/**, that brings it about and fails. Correct nothing yet. If no test can show it, say why in your last message and stop.
$ jig step
NEXT, step 1 of 3: The changed tests pass with the code as it was, so they do not show the fault. Change the test until it does. If that cannot be done, say why in your last message and stop.
$ jig step
NEXT, step 2 of 3: The test fails without a correction, as it has to. Make the smallest change that removes the cause, and look for the same mistake elsewhere:
TypeError: can only concatenate str (not "int") to str
$ jig step
DONE: end with your last message
```

What jig checks depends on the kind of work. It only looks at the current state, so the order in which the agent wrote things doesn't matter.

| Kind | What jig checks |
|---|---|
| `bug-fix`, `security-finding` | the changed tests run against the old code and fail. With the correction, all tests pass |
| `feature` | there is code and a test, all tests pass, and the changed tests don't pass without the code |
| `missed-mutant` | a test changed, and all tests pass |
| `flaky-test` | the tests pass three times in a row |
| `remove-feature` | none of the `--gone` words is left in the contents or names of the files that the work may change, and the tests pass |
| `refactoring`, `split-module`, `mechanical-change` | the tests pass. If lines of old tests are gone, jig lists them, and a person has to agree before the pull request |
| `performance`, `update-dependency`, `release`, `merge-conflict`, `migrate-data`, `failed-ci`, `review-findings` | the tests pass |
| `investigation`, `cannot-reproduce`, `write-issue`, `resume-work` | nothing. No program can judge these, so the agent gets the guide as a text |

The last step is the same for every kind: the checks pass, the change has nothing that `[[forbid]]` rules out, and an agent started with `jig work` changed only the paths of its job.

**Running tests against the old code** works like this: jig makes a temporary folder with the files from the commit where the work started, copies the changed test files into it, and runs `[test]` there. Then it does the same with the whole change, and this time the tests have to pass. That second run rules out a test that fails only because something is missing in the folder. Your worktree stays untouched. The temporary folder isn't a Git repository and has none of the ignored files, except those named in `share`. If your tests have to be built, they are built there from scratch.

For a `bug-fix`, jig refuses a test that doesn't start or isn't run there, because a compiler error doesn't prove there was a bug. For a `feature`, that is enough, because the new code wasn't there yet. jig recognizes both cases by the usual messages of compilers and test runners (`not_built` and `no_tests`).

jig remembers a result that proves something for exactly these file contents, so it doesn't repeat the run. It doesn't remember failures, because the cause may lie elsewhere. `jig take` and `jig check` ask the same questions again before the work moves on, whatever the agent says.

The steps with tests need `[test]` in `jig.toml`. If a change has no file that `test.only` names, for example because it only changes a document, it needs no test. If nobody gave the kind of work, only the last step applies, and jig says so.

**Which files are tests** depends only on their paths (`tests`), never on their contents. In a language that allows tests in the same file as the code, such as Rust, put new tests in a file of their own, such as `src/sum/tests.rs`. jig can't judge a test that sits next to the code. For a correction, the old code must already refer to that file (`mod tests;`), or the test won't run there. If it doesn't, put the test in another test file.

**If no test can show a change,** the agent says why and stops, and someone else decides. Use `jig take BRANCH MESSAGE --no-test WHY`, or `jig note no-test DIR WHY` for work that isn't merged back into another branch. The reason goes into the commit, and the existing tests still have to pass.

### The command in `[test]`

It gets the changed files, including tests, as arguments and runs the tests that belong to them. How precise that is depends on the command you choose:

| `command` | What it runs |
|---|---|
| `"make test #"` | all tests. The shell ignores everything after the `#` |
| `"npx jest --findRelatedTests"` | the tests that the runner finds for these files |
| `'python3 "$JIG_CLONE/.jig/test.py"'` | whatever your own script chooses. nook's is `examples/nook/jig/test.py` |

- It has to exit with 0 if all tests pass, and with another number if one fails.
- If every changed file was deleted, it gets no arguments and has to run all tests. `JIG_DELETED` lists the deleted files, one per line. It also gets the same variables as [evidence](settings.md#evidence-from-another-machine).
- If there was nothing to run, its output has to say so, as most runners do.
- `share` names things that Git ignores and the tests need, such as `node_modules`. They are linked into the temporary folder. If a link in there points back into the project, as npm creates for a workspace, it leads to the temporary copy of the code. That doesn't work for packages that point to your worktree in another way, such as those from `pip install -e`. For those, let the command name the folder of the code, for example with `PYTHONPATH=.`.
- If it is heavy, put `jig queue --` in front.

### Guides and the queue

**`jig ways`** lists the guides for particular kinds of work, and **`jig way NAME`** prints one.

**`jig queue [--kind NAME] [--alone] [--limit SECONDS] -- COMMAND`** runs a heavy command, such as a build, when its turn comes. All your repositories on one machine share the queue.

- Each kind has its own places. `build` and `measure` have one for every 3 cores and 8 GB of memory. `[[queue]]` in `jig.toml` adds kinds or changes the numbers. Within a kind, commands run in the order in which they came.
- `--alone` waits for everything that came before it, of every kind, and everything that comes later waits for it. That way its turn always comes.
- Output, input, exit code, and signals are those of the command. Ctrl-C ends the command and everything it started, by force after 10 seconds. `--limit` does the same after a given time and exits with 124. The default is one hour.
- The kernel frees a place when the process that holds it is gone. If `jig queue` itself is killed by force, its command keeps running without a place.
- A command that already has a place doesn't wait again if it calls `jig queue` itself.
- **`jig queue --list`** shows what is running and what is waiting, and since when.

Inside a nook task, only `step`, `ways`, `way`, and `queue` work. All other commands refuse.

## Reviews

**`jig review DIR FILE`** records one round of a review. FILE says what was looked at and gives every finding one of four answers. `jig way review-findings` shows the format.

| Answer | What has to follow | What it does |
|---|---|---|
| `real` | how to see it: an input, an order of events, or the test that fails without the correction | blocks the change |
| `not real` | the line that proves it, as `FILE:LINE`. The line has to exist | nothing |
| `later` | where it was written down | nothing |
| `ask` | what could happen. Use it for something that nobody could demonstrate but that concerns safety, lost data, or a secret | goes to the person. Every check mentions it, and the pull request doesn't merge by itself until they have decided |

It refuses a finding without an answer, a finding that disappeared from this round since the last call, and **a third round**. Rounds belong to the branch. If only the base branch was merged in since, it still counts as the same round.

After the second round, a small correction needs neither another round nor your decision. Give the same command a file that closes what is open: `corrected:` with the title of the finding, and `tested by:` with the test that fails without the correction. After a failed run of CI, you can name the failed job instead. jig refuses if

- a real finding of the last round is missing, or a newly added one has no correction,
- the test is neither in a test file nor in a file that changed since the last round, or GitHub knows of no failed run for the reviewed commit,
- more than `correction_lines` lines outside of tests changed since the last round, counting all corrections together. Changes from the base branch don't count, but changes made to resolve a conflict do. Tests in the same file as the code count as code.

In that case the change is too large or has the wrong shape. Make it simpler, or split it and start the smaller part on a new branch. You can also decide yourself:

**`jig decide`** is for you and needs a terminal. It finds the change that waits for you, or lets you choose if there are several. `jig decide DIR` is about a particular one. It shows what is still open, how much has changed since the last round, and what the lead suggests. Then you choose: one more round, or good enough as it is now. You can also look at all rounds first, change nothing, or type a reason of your own in any language. Otherwise, jig records the lead's reason if you follow the suggestion, or what it knew about the change if you don't. There has to have been a review before you can use it.

**`jig decide DIR --suggest round --because WHY`** is for the lead and prepares that decision, or `--suggest good`. It keeps the suggestion and its reason for you to see, and decides nothing, not even in a terminal. `jig next` then says `PERSON`. The suggestion lapses with the next round or the next change.

## Evidence

**`jig evidence NAME DIR [-- ARGS]`** runs the command for a piece of evidence and records it if the command exits with 0. It refuses if something isn't committed, the base branch isn't merged in, or the files changed while it ran.

**`jig agree`** is for you and needs a terminal, so an agent can't answer. It is for evidence with `person = true`: it runs the command, shows you the output, and asks whether you want the change. It finds what waits for you, or lets you choose if that is more than one thing. To name it yourself, use `jig agree NAME DIR`. Your answer holds for the current contents of the files. If one of them changes again, jig asks again, but changes elsewhere don't matter. Have the agent commit just these files first, for example a drawing of the screen, so that you can say no before anything is built. Other files may have uncommitted changes meanwhile.

**`jig note NAME DIR TEXT`** records evidence that has no command and isn't a review. The text needs at least four words. If the evidence has a command, `note` refuses.

**`jig measure DIR [--before COMMIT] [--setup SCRIPT] -- COMMAND`** runs a command before and after the change, alternating between them (before, after, after, before). It runs each 10 times, or `--times N`, after one warm-up run each. It makes temporary worktrees of both commits, and `--setup` builds each of them. If your programs are already built, use `--before PROGRAM --after PROGRAM` and write `{}` in COMMAND where the program goes. `--by` chooses what to compare: `time`, `cpu`, `memory`, or `output`, which is the last number the command prints. Less is better. The record has the median, the range, the number of runs, the load, the command, and the commit. A measurement takes a `measure` place in the queue.

A pull request of the kind `performance` needs such a record for its last commit, and at least one has to show a clear gain. **A gain is clear only if every run after the change is below every run before it.** A better median isn't enough. jig adds every measurement of that commit to the text of the pull request, including those that show no gain or a loss, and the number of measurements made for earlier commits.

**`jig check DIR [--body FILE]`** lists everything that is still missing for a pull request:

- something isn't committed, or the base branch isn't merged in,
- a piece of evidence is missing,
- a check fails. A check or nook gate that already passed on this commit doesn't run again,
- the change, a commit message, or the text of the pull request contains something forbidden,
- it conflicts with another open pull request,
- its kind is `performance` and no measurement shows a clear gain,
- its kind is `bug-fix` and it adds nothing to a test. If there can't be one, say why with `jig note no-test DIR TEXT`,
- it was started with `jig start` or `jig work`, and a step of `jig step` is open,
- its kind is `refactoring`, `split-module`, or `mechanical-change`, and a line of an old test is gone. `jig agree` shows you these lines and asks. Lines that moved to another test file don't count,
- a merge conflict marker is left in a file.

## Pull requests

**`jig ship TASK FILE`** runs everything in `check`. Then it approves the nook task, waits until nook has opened the pull request, and sets its text from FILE and its milestone. It refuses if the gates haven't run on the last commit, or if the text doesn't name the task's issue.

**`jig open DIR BRANCH TITLE FILE`** does the same for a worktree that isn't a nook task, and pushes it itself.

**`jig push DIR BRANCH WHY`** pushes a correction to an open pull request. It refuses while CI is running, and when there is nothing to correct: no failed job, no conflict, and no request for changes. It never force-pushes.

Pull requests only merge by themselves if `auto_merge` in `jig.toml` allows it. In that case, jig turns on GitHub's auto-merge.

**`jig rerun RUN [WHY]`** reruns the failed jobs of a CI run when the machine was at fault. Call it first without WHY: it shows the end of each failed job's log and saves the full logs. Then call it again and say why the change isn't at fault. It refuses if

- CI is still running, for this run or another one of the same pull request,
- nothing failed, or the pull request has a newer commit,
- the logs of this attempt weren't shown yet, or the reason has fewer than three words.

`jig rework` shows these reasons later.

**`jig merged ISSUE`** or `jig merged BRANCH` cleans up after a merge. It ticks the issue in the tracking issue on GitHub and pulls the base branch into the clone. It also removes the worktree and branch that `jig work` made, but only if everything is committed and a merged pull request has the last commit. It refuses while the issue is open.

## Watching and learning

**`jig watch`** prints a line whenever something moves, fails, overlaps, or stands still for too long. `--once` prints everything once. `OVERLAP` means that two changes touch the same file.

**`jig conflicts [--watch]`** tells you which open work conflicts. In a temporary folder, it merges the tasks, the worktrees of `jig work`, and the open pull requests with each other and with the base branch. It uses the current files of each worktree, including uncommitted ones. It fetches from `origin` and changes no branch and no file. Anything it couldn't look at gets its own line, `NOT LOOKED AT`, and is never counted as free of conflicts. `--watch` looks every 5 minutes and prints conflicts that are new or gone.

**`jig hot`** shows the files that many pull requests change.

**`jig rework`** shows how many rounds of CI the last pull requests needed, and why. It also lists rules in `jig.toml` that haven't refused anything since the first of these pull requests was opened. You may want to remove them, but jig won't do it for you. Keep a rule against rare and serious harm, such as a leaked secret, even if it never fires. A `[[forbid]]` and a `[[check]]` count when they refuse something, a piece of evidence when its command fails, a review when a finding was real, and a note when it was missing. nook's gates aren't listed, because jig doesn't see what they refuse.

## Setting up

**`jig init`** writes `jig.toml` and a draft of the project goals, unless they already exist. `jig init --person` writes your personal settings.

**`jig allow`** shows the commands that the repository would run on your computer and asks you to agree. It needs a terminal, and the mark is on "No" at first. Run it again after every change to `jig.toml`, `nook.toml`, or `.jig/`. See [Safety and limits](safety.md).

**`jig install`** adds a commit hook and a push hook to this clone. If you use nook, it also adds an agent to `~/.nook/nook.toml`. It shows you what it writes. If the clone already has other hooks, it refuses and tells you which lines to add by hand. The push hook only lets commits through that `open`, `ship`, or `push` has checked, and what `free_branches` and `approved_in_nook` in `jig.toml` allow. `--no-hooks` installs only the agent. That agent is a copy of the first one in your `nook.toml` with jig's instructions, so it has the same permissions, plus whatever `tools` adds. If you move the jig folder, run `install` again in each clone.

**`jig uninstall`** removes all of this again.

**`jig guide`** and **`jig rules`** print the instructions for a lead. **`jig test`** runs jig's own tests.
