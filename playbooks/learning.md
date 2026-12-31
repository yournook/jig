# Learn from what had to be done twice

Do this when `jig next` asks for it, which is after every ten merged pull requests, and at the end of a goal.

1. `jig rework 10`. The number of rounds says how much was done twice, and the reasons say where to look. Read the two worst pull requests, and not only the numbers.
2. Ask for each extra round: what could have been known before the pull request opened, and who could have noticed it?

   | It was known | Where the check belongs |
   |---|---|
   | From the text of the change alone | `[[forbid]]` in `jig.toml`, or a rule of the linter |
   | From running something quick | `[[check]]`, or a gate of nook |
   | From running something slow or on another system | `[[evidence]]` |
   | Only from the whole plan | how the issues were cut: `project.md` |
   | Only by judgment | one sentence in the instructions of the project |

3. Take one cause, the most frequent. Build its check, and prove it with one change that it refuses and one that it lets through.
4. Take out the sentence that the check has replaced. Instructions that only grow are read less each time.
5. Take out rules without effect. `jig rework 10` lists each `[[forbid]]`, `[[check]]`, and `[[evidence]]` that has refused nothing since the first of these pull requests was opened.
   - Ask why it is quiet. Nobody makes the mistake anymore, something else finds it first, or it looks at the wrong files. In the last case, correct it.
   - A rule against rare and serious harm, such as a secret or a signature in a commit, stays although it is quiet. That it is quiet is what it is for.
   - Propose the others to the person. Nothing goes by itself.
6. Try the sentences in the instructions too. Nobody can count what a sentence prevents. Leave one out for the next five tasks or so, and compare the rounds and the findings with those before. If nothing got worse, leave it out for good. Try one at a time, never one about safety, and remember that five tasks show only a large difference.
7. `jig hot`. A file that many pull requests change makes work wait for work. Split it before the next goal.

The same finding in two reviews is the sign for a check. Do not wait for a third.
