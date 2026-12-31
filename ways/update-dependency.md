# Update a dependency
When: a library, a tool, or a language gets another version.

## Steps
1. Say why now: a fault that is corrected, a weakness, the end of support, or only that it is new. The last one can wait for a quiet day.
2. Read the notes of every version between the old and the new one, and not only of the last. Write down what breaks, what is deprecated, and what has another default. A changed default is the one that no compiler shows.
3. Search for every use, also in scripts, CI, images, and documents.
4. One dependency for each change, but for those that belong together. Change the version and the lock file with the tool that manages them, and look at what else moved in the lock file.
5. Correct the uses. Take out what was only there to get around a fault of the old version.
6. Try what tests do not see: start it, build the package, look at one screen or one request.
7. Look at the package itself if it is new here or has a new owner: scripts that run on installation, new dependencies, the license.

## Done when
- The lock file has no change that you cannot explain.
- The last message names each breaking change, and where it did or did not matter.

## Usual mistakes
- Thirty updates in one change, and nobody knows which one broke it.
- The new warnings are switched off.
- The version is raised in one place and stays old in CI.
