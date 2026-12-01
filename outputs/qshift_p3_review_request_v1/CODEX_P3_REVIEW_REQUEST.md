# Request: independent Codex review of the P3 runner

**To:** Codex (the reviewer of P1 at `b30577d60` and P2 at `5b0bd1e88`)
**From:** the project owner, with Claude
**Reviewed commit:** `cd07d2dd4` (branch `claude/qshift-p3-runner`). It is also on `main` through PR #19, merge commit `6b61c79bb`, and later `main` commits did not touch `outputs/qshift_p3_runner/`.
**Start here:** `outputs/qshift_p3_runner/P3_REPORT.md`
**Updated:** to point to Claude's own mutation run, which has been on `main` since `8ed173f` (PR #22). See item 2 and the section "Claude's mutation run".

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
2. **Mutation run.** Claude has since run its own check-removal campaign on P3 (see below). It is not independent. Please:
   - repeat your P2 mutation approach on P3 with mutants you choose yourself, rather than re-running ours;
   - check whether our 8 new tests kill their survivors for the right reason;
   - say whether the two surviving backup layers and the static-only P1-02 test are acceptable;
   - report caught and survived mutants, and add tests that kill any survivors where you can.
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

## Claude's mutation run (not independent)

The run is in `outputs/qshift_p3_mutation_v1/`. Start with `MUTATION_REPORT.md`. It applied 30 check-removal mutants to temporary copies of P3, and the P3 runner itself was not edited.

- **P3's own tests:** they killed 18 and 12 survived. Each mutant was run against the tests selected for it; the unchanged copy passed all 16 selected tests.
- **New tests:** `tests/test_p3_survivors.py` adds 8 tests, which pass against the unchanged P3 and kill 10 of the 12 survivors.
- **Gaps those tests now cover:**
  - with its job check removed, a broker started an episode outside the guard's job;
  - the record's plan-digest check is the only layer for that field;
  - P1-06: an unfrozen entry module's code ran before the refusal;
  - a step could make its view's array writable again and edit the runner's store.
- **Weak spots to judge:**
  - `worker_plan_digest` and `broker_manifest_plan` survive the full 25-test `test_runner`;
  - P1-02 is killed only by a static (AST) test;
  - `prediction_not_copied` is equivalent with today's emitters;
  - several kills rest on the refusal message where another layer would also refuse.

Run the new tests from the repository root:

```powershell
python -B -m unittest discover -s outputs/qshift_p3_mutation_v1/tests -p "test_*.py" -v
```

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
