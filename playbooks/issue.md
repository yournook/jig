# Take one issue to a pull request

`jig next WHAT` says each step, from the start to the merge, as a command. It looks at what is there, so call it again after each step and do not keep a list of your own. What is left for you to judge:

- **The kind.** `jig ways` lists them. If you are not sure, ask whether the behavior changes on purpose. The kind decides what the work is checked for.
- **The files that it will change.** Take them from the code and not from the issue. If `jig start` or `jig work` refuses because of an overlap, give the work to the task that is there, or wait for it.
- **Who reviews.** An agent that did not write the change. What the author says about it is no proof. How to deal with the findings is in `jig way review-findings`.
- **Gather all findings before you send anything back.** One message with everything costs one round, and three messages cost three. If you know that something is wrong while the gates still run, stop them first. In a task of nook: `nook task stop TASK`.
- **A small thing** you can correct yourself: commit it in the worktree, and go on with `jig next WHAT`.
