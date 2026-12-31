# Build one pull request with several agents

For a change that is too large for one agent and has to arrive as a whole. All parts come together on one branch, which is called BASE here.

1. Make the worktree of BASE and say what the whole changes: `jig claim BASE --kind KIND --touches PATH...`. The parts stay inside of that. If it is wide, add `--alone`, or name its folders.
2. Cut the work so that no two parts change the same file. Put what they share, such as a type, into BASE first and commit it. What cannot be cut goes to one agent.
3. Write the job of each part into a file: what for, what is true at the end, how to check it. The rules are added for you, and `jig step` leads the agent through the work.
4. `jig work BRANCH --kind KIND --touches PATH... --brief FILE --onto BASE`, and start an agent with the sentence that it prints, word for word.
5. When the agent has ended, read the diff yourself. Then `jig take BRANCH MESSAGE` checks it, commits it, merges it into BASE, and removes the worktree.
   For branches that you made from BASE by hand, `jig claim BRANCH... --onto BASE` claims what each has changed so far.
6. When all parts are in, `jig next BASE` leads to the one pull request.
