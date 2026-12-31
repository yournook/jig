# A failed CI run
When: the checks of a pull request or of the base branch failed.

## Steps
1. See the first error in each failed job, once all of them have ended: `jig rerun RUN`. Group the jobs by cause.
2. Decide for each cause:
   - **The change is wrong.** Correct it, and run that check here first.
   - **The base branch is broken.** See whether the same job fails there. Correct it there, in a change of its own.
   - **The two do not fit together.** Each is fine alone: take in the base branch, then see it fail here.
   - **The machine.** No space, no network, stopped by the service: the log ends in the middle, or before your code ran. Run only the failed jobs again, once: `jig rerun RUN WHY`. The second time, look for a cause.
   - **By chance.** The same commit passed before: `flaky-test`. It is a fault even if the next run is green.
3. If it passes here and fails there, compare: system, versions of the tools, a clean copy against yours, number of processors, the user, the language, files that Git ignores.
4. Correct everything before you push.

## Done when
- Each failed job has a cause in one sentence.
- You have run the failed check here, or say why that is not possible.

## Usual mistakes
- "Run again" as the first step.
- A check is made weaker so that it passes.
