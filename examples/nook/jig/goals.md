# What counts

In order of importance. If two of these pull in different directions, the upper one wins, and nobody has to be asked.

1. **Nothing of the user is lost or gets out:** files, commits, logins.
   Seen by: nothing deletes or pushes what exists nowhere else without asking. No login is in a log, a commit, or a message.
2. **A result can be trusted.** What an agent says about its own work never decides whether it passed.
   Seen by: a task passes only through checks that ran apart from the agent, on the commit that is there.
3. **It is built with care.** The quality of a change comes before how many changes there are.
   Seen by: each change was reviewed, each thing that it promises has a test, and nothing real is left open.
4. **One person can lead a few agents.** That person can follow what goes on, and decides what matters.
   Seen by: `nook status` or the board says for each task where it is and whether it needs the person.
5. **It stays small and quick to change.**
   Seen by: `jig rework 10` shows fewer runs of CI for each pull request than the time before, and a change that adds code says what it could take out.

Not a goal: a software factory, which makes as much as possible at once.
