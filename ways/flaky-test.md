# Flaky test
When: a test passes and fails on the same code.

## Steps
1. Keep the output of the failure before you run anything again. It is often the only one that you get.
2. Read the test and what it calls, and look for these, the most frequent first: a fixed wait, a thing that is ready later than the test thinks, the order of a set or of files in a folder, a shared port, file, table, or variable, the clock, time zones, a random value, something that an earlier test left behind.
3. Prove the guess by force: put a delay at the place that you suspect, run the tests in the opposite order, or run two of them at once. It should fail every time then.
4. Decide what is wrong, the test or the program. If a user can meet the same order of events, it is a bug: go on with `bug-fix`.
5. Correct it so that the order does not matter: wait for the condition and not for a time, give each test its own port and folder, put the clock and the chance into the hands of the test.
6. Take the delay out. Run the test some fifty times, also while the machine is busy with something else.

## Done when
- You can say in one sentence which two events came in the wrong order.
- The forced failure is gone with the correction and comes back without it.

## Usual mistakes
- A repeat until it passes, or a longer wait. Both hide the next real fault.
- The test is switched off "for now".
- "It passed twenty times" for a test that failed once in two hundred.
