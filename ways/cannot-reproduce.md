# A fault that cannot be reproduced
When: somebody saw a fault, and it does not happen for you.

## Steps
1. Collect what is certain: the exact message, the time, the version, the system, what came right before. Separate what was seen from what was concluded.
2. Search the code for the message and go backwards. Which states lead there? For each one, ask what order of events makes it.
3. Compare the two worlds: version, data, rights, language of the system, time zone, speed, a second program at work, an update from an older version.
4. Take the most likely order of events, and write a test that forces it. If it fails in the reported way, you have a `bug-fix`.
5. Try by hand for one hour at most. Do not let something run all night in the hope that it comes back.
6. If there are several causes left and none can be proved, do two things. Make the bad state impossible or loud at the place where it does harm. Add to the message or the log what would have told the causes apart.

## Done when
- A forced order of events shows the fault. Or: the last message lists the causes that are left, what speaks for each, and what the next report will tell.

## Usual mistakes
- A likely correction is sold as the correction.
- The issue is closed because it did not happen again.
- More logs everywhere, instead of the one value that decides.
