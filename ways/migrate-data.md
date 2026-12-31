# A migration of data
When: the form of data that is already there changes: a table, a file of settings, a format on the disk.

## Steps
1. Look at the real data, and not only at the schema. Count the empty, the very long, the double, and the impossible values. Old versions of the program wrote things that the new one never would.
2. Say what happens at each moment: the old program with new data, the new program with old data, both at once during the update. If that cannot work, say how long it stands still.
3. For data that is in use, take small steps that can each be released: add the new form, write both, fill in the old entries, read the new one, stop writing the old one, remove it. The last step is a release of its own.
4. Make it safe to stop and to run twice. Work in portions, and know where it stopped.
5. What cannot be translated is an error that names the entry, or it is kept aside. Never drop it without a word.
6. Make a copy, and bring it back once. A copy that nobody ever brought back is a hope.
7. Try it on data of the real size. Look at the time and at what it locks.

## Done when
- The numbers before and after agree, and every difference is explained.
- A test starts from data that the old version really wrote, and not from what the new code makes.
- There is a way back, or the text says at which step it ends.

## Usual mistakes
- A migration that was released is changed. Write a new one.
- The migration uses the code of the program, which changes later.
- A default is put in for a missing value, and nobody can tell the two apart afterwards.
