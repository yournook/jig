# Bug fix
When: something does not do what it promises, and you can make it happen or see in the code why it happens. If you cannot, begin with `cannot-reproduce`.

## Steps
1. Say what should happen, what happens, and since when, if the history shows it.
2. Find the cause in the code: which decision is wrong, in which state, after which order of events. "It is null here" is where it was seen, and not the cause.
3. Write a test that brings about this state and fails. It has to fail for the reason that you found, and not because it does not compile. Keep the output.
4. Make the smallest change that removes the cause. Take out everything that a wrong guess left behind.
5. Search for the same mistake in other places, by its form and not by its name.
6. Ask what the fault has left behind, such as wrong data that is saved already. The correction does not repair that.

## Done when
- `jig check` finds the new test, and you have seen it fail before the change and pass after it.
- The last message says the cause in one sentence that explains everything that was reported.

## Usual mistakes
- A check for the bad value where it is used, while the place that makes it stays wrong.
- A retry or a longer wait.
- The test repeats the correction instead of what was reported.
