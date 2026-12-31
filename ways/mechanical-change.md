# A large mechanical change
When: the same small change has to be made in very many places, such as a new name or a new call.

## Steps
1. Do it by hand in three places that differ as much as possible. Now you know the rule and its exceptions.
2. Count the places with a search, and keep the number.
3. Write a script or use a tool that understands the language. A plain search and replace also changes texts, comments, and names that only look alike. The script can run twice without harm.
4. Compare its result with your three places. Then run it on one folder and read the whole diff.
5. Run it on everything. Look at a sample that you did not choose yourself, and at every place that the script left out.
6. Do the exceptions by hand, in a commit of their own. Keep the script in the text of the pull request.
7. Such a change conflicts with all other work. Do it when little is open, get it merged the same day, and run the script again on a new base instead of solving conflicts.

## Done when
- The search for the old form finds nothing, or the rest is listed with the reason.
- The number of changed places is the one that you counted.
- Old tests that the change goes through are shown to a person, who agrees to all of them at once: `jig agree old-tests DIR`.
- Something refuses the old form from now on, such as a rule of the linter.

## Usual mistakes
- Many agents do it by hand, and each does it a little differently.
- Improvements on the way. They hide in a diff that nobody can read whole.
- Files are changed that a tool makes.
