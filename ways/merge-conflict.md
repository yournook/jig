# A merge conflict
When: a branch and its base changed the same lines, or Git merges them and the result is wrong.

## Steps
1. Find out what each side wanted, before you look at the marks: `git log --merge -p`, the pull requests, the issues. You cannot join what you do not understand.
2. Take in the base branch with a merge. Do not write a branch anew that others or a review have seen.
3. Solve each place for what both sides wanted. Often neither text is right, because one side moved what the other one changed. Look for the new home of the code.
4. For files that a tool makes, such as lock files, take the side of the base and let the tool make them again. Do not join them by hand.
5. Look for conflicts that Git does not see: a function that has a new argument on one side and a new caller on the other, two migrations with the same number, the same thing added twice.
6. Build, and run the tests of both sides.

## Done when
- `git diff BASE...HEAD` shows only what this branch is for, and nothing that takes back the work of the other side.

## Usual mistakes
- The conflict is found at the end. `jig conflicts` shows it while both sides are still at work.
- "Ours" or "theirs" for a whole file.
- A deleted file comes back, because one side changed it.
- A large repair is hidden in the merge. Make it a commit of its own.
