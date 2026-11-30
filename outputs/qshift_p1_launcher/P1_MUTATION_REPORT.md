# P1: check-removal (mutation) runs

Status: run on the sampler-free fake study. No Stim sampling, no sealed data, and no study run. Claude wrote this; it
is not an independent audit.

## Question

For each check that P1 parts 1–5 rely on, is there a test that fails when that check alone is taken out?

## Method

`tests/mutation.py` holds 29 mutants, one per check. Each mutant:
1. copies this package and the three packages it imports into a new temporary tree. The repository is never
   changed.
2. disables one check in the copy, in one of three ways: turning a `need(...)` into a no-op, making a check function
   return "no problems", or replacing a refusal with `pass`.
3. runs the tests listed for that check from the copy.

A mutant whose tests fail is "killed". One whose tests pass "survived". Every change is applied and parsed before
anything runs.

## Results

- **First pass:** 24 of 29 killed. The 5 survivors are below. The per-mutant detail of this pass was not saved,
  because the output path was given in a form Windows Python could not open. Only the summary line remains, in
  `tests/MUTATION_RESULTS.json`.
- **After the test fixes:** the 5 survivors were rerun and all 5 were killed. The rerun results are in the same file.
  The 24 mutants killed in the first pass were not rerun, but the fixes only added tests and tightened assertions.

| Survivor | Why it survived | Fix |
|---|---|---|
| `attempt_claim` (the ledger's exclusive claim) | Its list named only test_09, where the outer check in `run_guarded` refuses first. That backup is intended. | Added the unit tests, which call `claim` twice directly. |
| `guard_parent_pid` | No test reached it. test_16 is refused earlier, for a missing record. | New `test_guard_imitations`: a forged record with the wrong parent pid must fail with "parent process". |
| `guard_job_limits` | Same as above. | The same test with the right parent pid and no guard job: it must fail on the job check. |
| `replay_rows_role`, `replay_labels_role` | The unit test accepted any exception, and without the role check, reading an evaluation partition still failed by accident, on a missing archive member. | The test now requires the refusal itself: "replay may not read". |

## Found

- **The test process already runs in a Windows job.** In the guard-imitation test, Windows reported this test
  process inside a job with no limits (flags 0, memory 0), probably the app's. So "inside some job" alone would never
  have been enough. Requiring the guard's exact limit flags and memory value is what separates a guarded start from
  this one.
- **Some checks back each other up on purpose:**
  - The attempt claim is checked by `run_guarded` before the guard and again by `ledger.claim` inside it.
  - An unfinished set of arm predictions is refused by `evidence.finish` in the job, and the scorer's member check
    would also refuse it.

  Each layer is now killed by some test on its own.

## Limits

- **29 mutants are not every check.** Unlisted checks include the freeze's git checks (code commit directly below,
  no other files changed), the seed-inventory screen, the lifecycle's own checks (covered by the hotfix tests), and
  most of `envcheck`'s path rules.
- **Removing a check is not the same as making it wrong.** For example, a bound check with `<` changed to `<=` was not
  tried.
- **A kill means some test failed, not necessarily for the expected reason.** For example, a different refusal could
  fire later. The 5 rerun mutants were killed for the intended reasons (see the tails in `MUTATION_RESULTS.json`).
  The first pass's reasons were not saved.
