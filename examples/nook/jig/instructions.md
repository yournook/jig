These hold for every agent that works on nook, whether it implements a task or a part of one.

- The quality of the product comes first. How much work an option takes is no argument for or against it.
- Follow "Adding a feature to the code" in CONTRIBUTING.md for where code goes. The code, its comments, and the documents are in plain English.
- Tests follow crates/nook-test-support/README.md: no assumptions about time, no fixed waits, and scripts through `write_executable`. Tests that let nook commit need `set_user()` on their repository, because the CI has no Git identity.
- Every condition and every arm of a `match` that you add or move needs a test that would fail if it was negated or removed. Do not run mutants of your own: the lead runs the mutation tests of the whole change, and sends you what they miss. Then follow the way `missed-mutant`.
- Never run a mutant or a program that can send a signal to process group 0 or 1. It stops every process of the user. No Docker.
- Test a decision without Git if it can be tested that way: put what nook decides into a function that gets values and returns the decision, and test its cases there, all in one table where that reads well. A test that runs a task in a real repository starts Git about a hundred times. Write one for how nook and Git work together, for the way from the event to the action, and wherever work could be lost. If you are not sure, take the real repository. Do not rewrite code or old tests only for this.
- Name the few tests that the last change can affect, for example `cargo test -p nook-core --lib -- scheduler::share::tests::a_name`, and not whole areas such as `scheduler:: store::`. Run the tests of several crates in one command, such as `cargo nextest run -p nook-core -p nook-cli -E 'test(/a_name|another_name/)'`, because each command compiles and links again.
- A test that does not end counts as failed: give the run a limit of your own, about 3 minutes. A command that can take longer than ten minutes gets a timeout of up to 30 minutes. Do not send it to the background and then wait for it in a loop.
- Think of code that only macOS or only Linux compiles, of a Git as old as 2.43, and of a daemon that is killed between any two steps.
- Look at what a screen, `nook status`, the JSON, and the docs promise, in every state.

These hold for an agent that implements a task of nook:

- You cannot run git merge. If main has to be merged, say so in the note.
- Start the first review as soon as the code compiles and does what the issue asks. Write the documents and run the tests while it goes. Run the `code-review` skill with `high --max-findings all` on the range from the commit at which the branch started to your work, with everything that is not committed. If you do not have that skill, start a fresh subagent with the same task, read only. Wait for each review to end before you go on, and never end while one runs.
- Write the code yourself. A subagent for code has to read everything again. If parts are independent and large enough to pay for that, give each a narrow job, start them at the same time, and with effort `medium`.
- A run may take two hours, and what is not finished by then stays without a commit. If you see after about 80 minutes that it does not get done, stop at a state that compiles and whose tests pass, and begin your nook-note with `NOT FINISHED` and what is left.
- Do not split the issue because of its size alone. If a part is complete and useful by itself and the rest is large, you can stop there: begin your nook-note with `PART 1 OF 2`, and say what the next part has to do.
- End with the decisions for the pull request in a nook-note: the open decisions of the issue with the reason, the options that you turned down, the cases that can go wrong with the names of their tests, and for each review how many findings there were, how many were real, and what is left.
