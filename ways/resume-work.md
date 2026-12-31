# Resume interrupted work
When: work was left in the middle, by another agent, a crash, or yourself some days ago.

## Steps
1. Change nothing yet. Collect what is there: `git status`, `git stash list`, `git worktree list`, the commits that the base does not have, `nook status` if nook runs it, and `jig next`, which says what each open piece of work lacks.
2. Trust the files and not the last message. Where both speak about the same thing, look at the thing.
3. Keep it: commit what is not committed on its branch before you try anything.
4. Find out what the work was for, from the issue and the commits. Say in a few lines what is done, what is half done, and what is not begun. Half done is the dangerous part: a file that was written by half, a step that runs twice.
5. See what the world did meanwhile. Is the issue still open? Did somebody else solve it? Has the base moved?
6. Take in the base, and run the checks. From a red state, go back to the last good one, instead of building on it.
7. Decide: go on, or begin anew. A small change on an old base is often written faster than it is merged. Keep the old branch until the new one is merged.

For a task of nook, `nook task resume` goes on in the same conversation and `nook task retry` begins a new one on the same files.

## Done when
- You can say what the next step is and why, and nothing that was there is lost.

## Usual mistakes
- The plan of the last conversation is carried on although its reason is gone.
- Two agents go on with the same work. Look for a running one first.
- Leftover worktrees and branches are deleted without looking for commits that exist nowhere else.
