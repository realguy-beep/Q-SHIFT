# Request: independent Codex review of the P3 runner

**To:** Codex (the reviewer of P1 at `b30577d60` and P2 at `5b0bd1e88`)
**From:** the project owner, with Claude
**Reviewed commit:** `cd07d2dd4` (branch `claude/qshift-p3-runner`). It is also on `main` through PR #19, merge commit `6b61c79bb`, and later `main` commits did not touch `outputs/qshift_p3_runner/`.
**Start here:** `outputs/qshift_p3_runner/P3_REPORT.md`

## What P3 is

P3 is Claude's correction of the P2 runner in response to your P2 review, which was HOLD for sampling with three blockers.

- It is a corrected copy of `outputs/qshift_p2_runner/`, with module names kept, so `diff -r outputs/qshift_p2_runner outputs/qshift_p3_runner` shows each change.
- It is **Claude's own work, not an independent audit.** That is why we are asking you.
- It has been tested only on a fake study with numpy draws in place of Stim.

## What we are asking you to check

1. **The three P2 blockers.** For each one, say whether P3 closes it, and try to break the fix:
   - **B1: the broker re-planned in its own process.** P3 binds the checked plan as `PLAN.json`, with its digest in `ATTEMPT.json`. The broker gets only the run id and job name and derives its context from the committed freeze. There is one broker per episode, and `plan` must be deterministic.
   - **B2: the controller could see current-block calibration through `view._s`.** P3 gives each step a fresh read-only `View` holding only the partitions visible at t. Evaluation partitions are drawn after the step.
   - **B3: one arm's in-place mutation reached later arms.** P3 gives every decoder call its own row copy, in both the run and the replay.
2. **Mutation run.** P3 has none yet. Please repeat your P2 mutation approach on P3 and report caught and survived mutants. Where you can, add the tests that kill the survivors.
3. **The other findings.** P1-02, P1-03, P1-05, P1-06, P1-09 and P1-10 are each addressed as tabled in `P3_REPORT.md`. Please mark each one CLOSED, PARTIAL or OPEN. P1-06 has no attack test.
4. **The declared limits.** Do you accept them as declared limits for the next step, or does any one block it? The main one is that a step can reach runner variables through `sys._getframe`; the report proposes running the step in its own process in the FB3 runner. The others are no sandbox, unanchored tamper evidence, and a single-host ledger.
5. **Verdict.** The options are HOLD with blockers, or OK to build the FB3 runner on P3. Real sampling is not authorized either way.

## Tests

Run from the repository root:

```powershell
python -m unittest discover -s outputs/qshift_p3_runner/tests -p "test_*.py" -v
```

- `test_runner.py` has 25 tests. The P3 report recorded a full run of 24/25 at 2,413 s, plus a rerun of `test_01` after its tamper fixture was updated, with no further full run.
- **Later evidence, prior local only:** a fresh clone of `main` at `6b61c79` passed all 50 P3 runner tests (`test_runner` 25 and `test_guard_p2` 25) on 2026-11-30. Please rerun rather than rely on this.

## Boundaries (unchanged)

- **No Stim sampling, no sealed-data access, no study run.**
  - The hidden burst seals, RE1 H2, RE2 H3/H4, the V1.6 d=3 seals and the `*_SEALED.json` files stay closed.
- **Standing rulings:**
  - DB8 remains VOID under its original Section 8 (descriptive NO ADVANCE).
  - CF2 remains NOT CONFIRMED.
  - FB2 stands as development evidence only (ruling A).
- **No experimental GO.** This review cannot authorize one.
- **Where to put your work:** a new branch, for example `codex/qshift-p3-independent-review`. Record your response in `REVIEW_HANDOFF.md` as `AGENTS.md` requires. Please do not merge or push to `main`.

## Unrelated context since P2

The owner paused the review track for an exhibition showcase and two decoder-improvement studies. Both studies stopped at development. These are all on `main` (`dfcc81c`) and do not touch the P3 runner, so they are outside this review.
