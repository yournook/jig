# Feature
When: the behavior changes on purpose, and somebody can do something that they could not do before.

## Steps
1. Follow one request through the code from its start to its end, and note where the new behavior belongs.
2. Write the shape first: the types, the states, and who may change them. If the choice is hard to undo, compare at least two shapes, and say why the other one lost.
3. List the cases that can go wrong. Then write the code, and a test for each case.
4. Look at the edges: nothing there yet, one, very many, a name with odd characters, two at the same time, the old data.
5. Try it as a person would, with the program itself, and not only through tests.
6. Take away what the change made needless, and change every document that tells the old story.

## Done when
- Somebody who reads only the documents can use it.
- Each case of the list has a test that fails without the code for it.
- The feature is there as a whole, or cannot be reached yet.

## Usual mistakes
- A setting for a question that you could have decided.
- The error path is written last and tried never.
- The new case hangs on the side of the old design, with an `if` in five places.
