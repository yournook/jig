# Performance
When: something is too slow or uses too much memory, disk, or money.

## Steps
1. Say who waits, for what, and how long it may take. Without that number there is no end to the work.
2. Measure the real case at least five times, on a quiet machine. Write down the spread. Say what the time is spent on, from a profile and not from reading the code.
3. Say before the change which result would make you drop it.
4. Look in this order: do not do the work at all, do it once, do less of it, do it together, do it at the same time. Only then make it faster.
5. Change one thing at a time, and measure in the same way. Keep it only if the gain is larger than the spread.
   `jig measure DIR -- COMMAND` runs the command before and after the change in turns and records all numbers. The pull request needs that for its last commit, with every run after below every run before, and gets the numbers by itself. On a machine that others use, `--by cpu`, or a count that the command prints with `--by output`, says more than the time.
6. Show that the result is the same, also for the largest and the emptiest input.

## Done when
- The numbers before and after are on record, and the last message says what the input was and what got slower.
- Something notices if it becomes slow again, such as a test that counts requests or steps. A test that measures seconds is unreliable.

## Usual mistakes
- The second run is faster because of a cache and not because of the change.
- A cache without a rule for when its content is old.
- The mean gets better and the slowest case gets worse.
