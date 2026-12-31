# A security finding
When: somebody or a tool says that the software can be attacked.

## Steps
1. Keep it where only those can see it who have to. No public issue, no telling name for a branch, no commit message that explains the attack.
2. Follow it from the input that an attacker controls to the harm. Say who can do it, from where, with which rights, and what they get. If the way is broken somewhere, name the line that breaks it.
3. If it is real, tell a person now: how bad, since which version, whether there is a sign that it was used. If a password or key was in the open, it has to be replaced first. Deleting it from the repository does not help.
4. Write a test with a harmless version of the attack.
5. Correct it at the edge where the untrusted value comes in, with what the language or the library offers for that. Allow what is known to be good, instead of forbidding what is known to be bad.
6. Search for every other way to the same place, and for the same mistake elsewhere.
7. Let a person decide when and how it becomes public.

## Done when
- The attack fails, and so do its variants: other encodings, other cases, a second request at the same time, the old interface.
- Somebody who did not write the correction has tried to get around it.

## Usual mistakes
- It is turned down because "nobody would do that".
- The value is cleaned at the place of the report and nowhere else.
- The report of a tool is believed or thrown away without following the way.
