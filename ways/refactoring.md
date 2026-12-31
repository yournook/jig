# Refactoring
When: the code should become simpler, and nobody outside of it may notice.

## Steps
1. Say what stays: what users, files, requests, and screens show. If a test of that is missing, write it first, on the old code, and commit it by itself.
2. Say in numbers what gets better: lines, files that a usual change touches, layers between a question and its answer.
3. Go in steps that each compile and pass. Move first and change later, never both in one step, so that a reader can follow the diff.
4. Change every caller and delete the old way in the same task. Two ways at once are worse than the old one alone.
5. Compare the numbers. If they did not get better, take the change back and say so.

## Done when
- No line of an old test is gone. Checks refuse that until a person agrees, because a program cannot say whether the test was about the inside. Moving a test is fine. If one had to change, say why for each.
- The old names are gone, also from the documents and the comments.

## Usual mistakes
- A correction of a fault is hidden in it. That is another task.
- A new layer for a second use that does not exist.
- Odd code is tidied away that was there for a reason. Look into the history of the line first.
