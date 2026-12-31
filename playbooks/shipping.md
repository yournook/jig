# Open a pull request and see it merged

A pull request opens once, when everything is there. One that opens early costs a round of CI for each correction, and everybody who looks at it looks twice. `jig next DIR` says what is missing and in which order, and `ship`, `open`, and `push` refuse until it is there. What is left for you to judge:

- **The text.** What is different for a user, why, what you decided, how to try it, and what is not in it. If a screen changed, add a picture.
- **What `jig conflicts` says.** Decide which of two changes is merged first. The other one waits and takes it in, before its evidence is made.
- **Why CI failed.** The logs come from `jig rerun RUN`. Whether the change, the base, the machine, or chance was at fault is yours to say: `jig way failed-ci`.
- **When to tell the person.** When it can be merged, and not before.

`JIG_BY_HAND` is for people.
