# Split a file or a module
When: a file has several reasons to change, and work waits for work there. `jig hot` shows which.

## Steps
1. Look at which parts changed together in the history. Cut between things that change for different reasons, and not into equal lengths.
2. Name the parts first. If a part has no name but "utils" or "part 2", the cut is wrong.
3. Look at what the parts share. Data that both write is the real knot: give it one owner before you cut.
4. Move without change, one part for each commit, so that Git and the reader see a move. Keep the old way in only for callers outside the repository.
5. Move the tests with their part.
6. Make inside what only one part needs. The new edge is worth something only if it is narrow.

## Done when
- The behavior is the same. No line of an old test is gone, which checks refuse until a person agrees. A test that moved with its part is fine.
- A usual change of the last weeks would touch one of the parts and not all of them.
- The parts do not need each other in a circle.

## Usual mistakes
- Five files that always change together. That is worse than one long file.
- Everything becomes public so that it compiles.
- The move and an improvement are in one commit.
