# Write a good issue
When: work has to be described for an agent or a person who knows only the repository.

## Steps
1. Title: what is different afterwards, for whom. "Show why an upload failed", and not "Improve uploads".
2. Say the problem before the solution: who meets it, what happens now, how to see it. For a fault, the exact message and the steps.
3. Say what is true at the end, as sentences that somebody can check with yes or no. Three to six are enough. If there are ten, there are two issues.
4. Say what is not part of it, above all what a reader would think of by themselves.
5. Name the places in the code that you looked at, and the decisions that are made, with the reason. Mark which decisions are open and who makes them.
6. Name what it needs first, and which files it will probably change.
7. Read it as somebody who knows nothing of your conversation. Each "as discussed" is a hole.

## Done when
- Somebody else could write the tests from the text alone.
- It is one task: one run and one pull request. `jig plan` says whether another issue of the plan changes the same files.

## Usual mistakes
- A solution without the problem. If the solution does not work out, nobody knows what to do instead.
- "And while we are there".
- Passwords, names of customers, or a weakness in security in a public issue.
