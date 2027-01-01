# Make a release
When: a version is prepared for the people who use the software.

## Steps
1. Read how this project makes a release, and follow that. What it does not say, find in the last release: the files with the version, the notes, and the names of the tags.
2. Look at everything that changed since the last release, and not only at the titles. Write down what people have to do after the update, what looks or works differently, and what is new.
3. Choose the version from that list. A change that breaks something for somebody decides it, however small it is.
4. Change the version in every place at once: the package, the lock file, the formats of files and messages, the documents, and examples that name it. Nothing else belongs into this change.
5. Write the notes for a person who uses the software and does not know the code. Begin with what they have to do.
6. Build the files the way the release builds them, and try them where nothing of the project is installed: install, start, one real job, update from the version before, go back, remove.
7. Follow the documents word by word while you try it, and correct each place where you had to know more than they say.
8. Publishing cannot be taken back. Hand it to the person who decides, and say what was tried and what was not.

## Done when
- The files that were tried are the files that will be published, or are built from the same commit.
- Somebody who never used the software got from the documents to a result.

## Usual mistakes
- The last corrections come after the files were tried.
- It was tried only on the computer on which it was written, where everything needed is there already.
- A published version is replaced. Make a new one instead.
