# ADAPT3 stage A build notes

Built and run under the owner's "Build, run stage A". Stage B code is not written. One author (Claude) for protocol, code and tests; no independent review. No sampling; every Stim sampler is blocked in the process.

- **Tests:** 13 pass, on toy features and bank classes. Five deliberate faults each fail a check. No distance of an OUT class was computed before the freeze.
- **Timing** (random matrices): 28.5 minutes for all 503 candidates and 3,492 truth columns, so there is no candidate restriction (cut declared in the code: 45 minutes).
- **Choices the protocol left open:** the OUT5 hash is over the JSON list of the class's weight-5 supports; OFF is a candidate with one model; OUT4 and L = 2 are computed and reported and change nothing; q_X = 0.008 and 0.013 are off the candidate grid and 0.010 is on it.
- The protocol says "accepted-class candidates"; the minimum is over every catalogue class and OFF, not only the class the rule would name. That overstates acceptance, so it is conservative for GO.
- Section 7's checks that need samples belong to stage B.
