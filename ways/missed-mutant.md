# A mutant that no test noticed
When: mutation testing changed a line, such as `<` to `<=`, and all tests still passed.

## Steps
Ask for each one, in this order, and stop at the first yes:
1. **Is the code needless?** A condition that is always true, a value that nobody reads: remove it. Code against a rare failure is needed, also if no test reaches it yet. If you are not sure, keep it.
2. **Can nobody notice the difference?** If the mutant changes nothing that a user or another part sees, no honest test can fail. Write the code more simply, so that there is nothing to mutate, or leave it and say why nothing changes.
3. **Otherwise a test is missing.** Find the input for which the two versions differ, and write down what should come out from the rules of the product, and not from what the code returns. A limit needs a test at the limit and one beside it.
4. Try only these mutants again, and see each one caught by the test that you meant.

## Done when
- Each one has one of the three answers in the last message.
- You have seen every new test fail with its mutant.

## Usual mistakes
- A test that repeats the code: it compares the constant with itself, or counts the calls of an inner function.
- A mutant counts as caught because an unrelated test failed by chance. Look at which test it was.
- Trying a mutant by hand that can delete files or stop processes. Do that only in a machine that you can throw away. And take the change out again.
