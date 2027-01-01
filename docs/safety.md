# Safety and limits

## What runs on your computer

**The commands in `jig.toml` and the gates in `nook.toml` are code from the repository, and they run with your full permissions.** There is no sandbox around them, and any repository you clone can contain such files.

That is why jig runs none of them until you agree with `jig allow`. Your agreement is for one repository and for the current contents of `jig.toml`, `nook.toml`, the `.jig/` folder, and the file named in `agent.instructions`. If one of them changes, you have to agree again. `jig allow` needs a terminal, so an agent can't agree for you. It writes control characters out, such as `\x1b`, so a command can't hide itself on the screen. jig doesn't look at scripts elsewhere that these commands start, so read those yourself.

jig itself only talks to Git, `gh`, and nook if it is installed. It stores its records in `~/.local/state/jig/HOST/OWNER/NAME`, the queue in `~/.local/state/jig/queue`, and compiled Python files in `~/.local/state/jig/python`.

## What it can't prevent

### Agents that work around it

- **An agent with a shell can bypass everything here.** It can use `JIG_BY_HAND=1` or `git push --no-verify`, write a record itself, or fake a terminal. jig's commands help an agent that forgets something, but they can't stop one that wants out. Use GitHub's branch protection for anything that must never happen.
- **A suggestion is only a text.** With `jig decide DIR --suggest`, an agent writes what it would do and why. jig shows you that as its suggestion, and doesn't check the reason.
- **The hooks belong to one clone.** Another clone doesn't have them, and neither does the GitHub website.

### Reviews and tests

- **jig can't judge a review.** It knows that every finding has an answer. It doesn't know whether an input really shows the fault, whether the named line proves anything, whether a finding was left out, or whether something marked `not real` or `later` is a safety problem. It also can't know about a review that nobody recorded, or that a new branch contains an old change. The same goes for notes.
- **For some work, jig only sees that a test exists.** If the work started with `jig start` or `jig work`, jig has seen the changed tests fail without the change. For other work, and for corrections after a review, it hasn't.
- **A test that fails without the change can still be a poor test.** `jig step` shows that the changed tests as a group notice the change. It doesn't show that each one does, or that they cover every case. A test that merely repeats the code passes too. Leave that to the review, and to mutation tests if you have them.
- **A test can fail for the wrong reason.** In Python or Ruby, a test that calls a function added by the change fails without it. To jig, that looks the same as a test that shows a fault. The review has to tell them apart.
- **`[test]` is only as good as its command.** jig can't tell if the command leaves out a test that belongs to a file.

### Measurements and rules

- **A measurement is only as good as its command.** jig doesn't know whether the command exercises what the change is about, or whether two programs were really built from the commits you name. If someone keeps measuring until chance helps, all of those measurements end up in the pull request.
- **A rule that never fires may still be needed,** and one that fires often may be a bad rule. Some sandboxes, such as Codex's, let an agent write neither jig's records nor the Git folder. In that case jig can't count refusals in a task, and `jig step` says so.

### Overlaps and conflicts

- **A claim is a promise.** If an agent changes other files, you only find out once it has done so. `jig watch` tells you then, but it stops nothing.
- **Tasks started in nook itself have claimed nothing.** `jig watch` names them.
- **`jig conflicts` compares text.** Two changes can merge cleanly and still break each other. You only see that by running the tests on both together.
- **`jig conflicts` can't see everything.** It misses files that Git ignores, changes an agent hasn't saved, work in another clone that isn't on GitHub, and pull requests into another branch. If setting up a worktree creates files that Git doesn't ignore, they count as changes.
- **GitHub lists at most 100 files of a pull request.** If there is an overlap in the others, it only shows up as a conflict.

### Commands that act for you

- **`jig rerun` knows that the logs were shown,** but not that anyone understood them.
- **With `passed_in_nook`, nook alone decides what is pushed for tasks that aren't jig's.** A task from `jig start`, or one in which jig's agent did a run, still needs `jig ship`. For all others, what counts are the gates in `nook.toml`, nook's own judgment of when a person has to look, and your approval if it asks for one. jig's review, evidence, and checks are skipped. Whoever can run `nook task approve` can approve such a task, and that includes an agent with a shell, because nook records its approval as yours. CI still runs on the pull request. The setting is off by default, and it only counts after `jig allow`.
- **`jig ship` approves the nook task.** In `nook lead`, nook has Claude Code ask you before `nook task approve`, but it can't see that command inside `jig ship`. To be asked there too, add a rule for `jig ship` to your Claude Code settings.
