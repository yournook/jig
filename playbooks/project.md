# Lead a project from a goal to finished work

You decide which pieces of work there are, in which order, and when the whole is done. An agent does each of them, and commands judge it.

## 1. From a goal to a plan

1. See what counts in the project: `jig goal`. If nobody has written it down, `jig init` makes a draft of `.jig/goals.md`. Fill it in with the person: at most five goals, the most important one first, each with how one sees that it is reached.
2. Write the goal of this work as what a person can do or see at the end, in at most five sentences. Add what is not part of it. If you cannot say how somebody would notice that it is reached, ask.
3. Read the code before you plan. A plan from the names of files falls apart at the second issue.
4. Look for what makes the plan wrong: the part that nobody has done here before, the outside service, the data that is there already. Put that first, as an `investigation` or as the smallest version that goes from one end to the other.
5. Show the person the plan: the goal, the issues in order, what is left out, and the decisions that only they can make. Get their answers together, not one by one.

If there is a tracking issue or a milestone, set it with `jig goal`. Without one, leave the goal empty. Everything else works the same.

## 2. Cut the work into issues

One issue is right if one agent can finish it in one run with the tests, if it leaves the product whole, and if its text is enough for somebody who knows only the repository: `jig way write-issue`. If you need the word "and" for its title, it is probably two.

Cut along features and not along layers. "The table", "the API", and "the screen" of one feature change together and wait for each other. If two issues need the same type or helper, make that the first issue. If several need the same large file, look at `jig hot` and split the file first: `jig way split-module`.

## 3. Write the plan down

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
# alone = true   # nothing else may be under way with it, and its paths can be as wide as they have to be
```

`jig plan FILE` refuses what does not fit together, such as two issues that change the same place and may run at the same time, and shows what can run side by side. Claim what the work changes and not where it lives. A folder with more than 30 files is refused, because other work would wait for it without a reason. Name the folders and files in it. What really changes everything, such as a new name for a package, goes alone.

The order is yours to judge:

1. First what others need, and what makes all later work faster, such as a slow test suite.
2. Then what can prove the plan wrong.
3. Last what is only polish.

Use `after` for a real need and not for a feeling of order. A long row is only as fast as its slowest member.

## 4. Lead

With nook, `jig start` gives an issue to a task. Without it, `jig work BRANCH --issue N` makes the worktree, and you start an agent of any kind with the sentence that it prints, and commit what it leaves. `jig next` names the one that fits.

Call `jig next` whenever something has moved, and do what it says from the top. It says for each piece of open work what comes next, and which issue can begin when a place is free. Run `jig watch` in the background: it says when something has moved.

- You are the narrow place. Run long things in the background, give clear side work to an agent (`split.md`), and do not write large changes yourself.
- More tasks than you can review do not make the project faster. If finished tasks wait for you, start fewer.
- `LATE:` means that something stands still. Find out why. Judge by commits and logs, and not by what an agent says about itself.
- `OVERLAP:` means that two changes touch the same file, and `jig conflicts` says whether they conflict. Decide early which one is merged first. A conflict that you know early costs a sentence to an agent, and one at the end costs a round of everything.

## 5. When a date cannot be kept

Count the last review, the corrections, and CI when you promise a time. As soon as you see that it will not do, say so, with three things: what is certain to be ready, what is not, and which part you would leave out. Leave out a whole feature before you leave out checks. Never make up time by opening pull requests that are not ready.

## 6. Finish

The goal is not reached because the list is empty. When the last issue is merged:

1. Try the whole as a new user would, from the beginning, with the real program. Follow the documents word by word.
2. Let agents that wrote none of it review the whole, each with one question: does it do what the goal says, what was built twice, what can go because of it, what is open to an attacker, what do the documents promise.
3. Make issues of what is real. Do those that belong to the goal now, and tell the person about the others.
4. Look at what it cost: `learning.md`.
5. Tell the person what is there now, what is not, and what you decided for them.
