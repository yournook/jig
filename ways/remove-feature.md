# Remove a feature
When: something should be gone, for users and in the code.

## Steps
1. Find out who uses it: the records of its use if there are any, the documents, scripts, other repositories. "I do not know anybody" is no answer. Say it as an open point.
2. List all of it, from the outside to the inside: buttons, commands, options, addresses, settings, events, tables, jobs, permissions, texts, translations, tests, documents, and dependencies that only it needed.
3. Decide what each user of it gets: an error that names the new way, a time in which both work, or nothing. An old setting that is silently ignored is the worst of all.
4. Take away the entry first, then what nothing calls anymore, until the search finds nothing. Let the compiler or a tool for dead code help.
5. Data comes last and in a change of its own: `migrate-data`. A program that is rolled back still wants its table.
6. Look at what is left. Often a layer or an option was only there for two cases, and now there is one.

## Done when
- A search for its names finds only the history and the note about its removal.
- Somebody with an old setting, link, or file gets an answer that helps.

## Usual mistakes
- It is switched off and stays in the code.
- The tests that failed are deleted without a look. One of them can be about something else.
- A shared helper goes with it.
