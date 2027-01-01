# Findings of a review
When: a person or an agent has reviewed a change and found something.

## Steps
1. Gather the findings of all reviews first. Put together those with the same cause.
2. Check each one in the code, as if it were wrong, and give it one answer:
   - **real**: you can show it, with an input, an order of events, or a test that fails without the correction. Only this stops the change.
   - **not real**: name the line that proves it.
   - **later**: true, but no part of this change. Write it down, for example as an issue, and say where.
   - **ask**: you could not show it, but it is about safety, lost data, or a secret. It goes to the person, and never away without a word.
3. Write them into a file, and record the round with `jig review DIR FILE`:

   ```
   looked at: the whole diff against the issue, by an agent that did not write it

   real: The last line gets lost
   shown by: a file without a new line at its end, see test_last_line
   not real: The list is read twice
   because: src/list.py:41 keeps the first result
   later: The help names an old option
   written in: the issue, as # and its number, an address, or a file
   ask: Two runs at once could write over each other
   could do: a record gets lost, and nobody sees it
   ```

   A line that begins with a blank goes on with the one before it.
4. Correct what is real by cause. Three findings at one place often mean that the shape is wrong, and one simpler design removes all three.
5. Write a test for each real finding that fails without the correction.
6. Have the corrections looked at once more, only them, with fresh eyes. That is the second round, and the last one.

A merge of the base branch is no new round. The first commit of your own after a round is.

## After the second round
If something real is still open, or CI fails later, a **small** correction needs no third round and no person. Correct it, commit, and give `jig review DIR FILE` a file that only closes what is open:

```
looked at: the corrections since the second round, line by line

corrected: The last line gets lost
tested by: tests/test_list.py test_last_line
corrected: The linter found an unused name
tested by: the job lint of CI
```

- Name each real finding of the last round, with the same title. Its test has to be there.
- For a failure of CI, name the job. GitHub has to say that it failed for what was reviewed.
- If you notice something else that is real, never leave it out because of the rounds. Add it as `real:` with `shown by:`, correct it, and close it in the same file. What you cannot show and is about safety, lost data, or a secret is still an `ask:`.
- At most 100 lines outside of tests may have changed since the last round, all corrections together. The project can set another limit.

If it is more than that, stop correcting. The design or the size of the change is the fault: make it simpler, or cut it and begin the smaller part on a new branch. Otherwise the person decides: one more round, or good enough as it is. Prepare that, so that they only choose: `jig decide DIR --suggest round --because WHY`, or `--suggest good`. WHY is for the person, in their language, and says in a sentence what you would do and what could go wrong. Then ask them to run `jig decide`.

## Done when
- Every finding has an answer, nothing real is left, and `jig review` has said `noted review`.
- The person knows of each `ask`, with what you suggest: `jig decide DIR --suggest good --because WHY`, or `round`.

## Usual mistakes
- Everything is accepted, to be polite. A wrong finding makes good code worse.
- A finding about safety gets `not real` because nobody could show it. That is an `ask`.
- `later` for something that this change broke.
- A finding is answered with a comment in the code.
- Each correction adds an exception. Look for a rule that needs none.
