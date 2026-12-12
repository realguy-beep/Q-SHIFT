# FB3 Stage 1: build notes

**Claude's own work, not independently reviewed.** This is the Stage 1 build of `outputs/qshift_fb3_plan_v1/FB3_BUILD_PLAN_DRAFT.md`, approved by the owner on 2026-12-02: "Approve as recommended" (Stage 1 only) and "Full replay at admit".

- **Boundaries:**
  - No Stim sampling.
  - No sealed data read.
  - No seeds, parameters, identities or freeze written: those are Stage 3.
- **Owner approval still needed:** Stage 2 (fidelity, which samples on historical seeds) and Stage 4 (the run).
- **Prior decisions unchanged:**
  - The P3 Codex review was **waived** by the owner, not passed (`outputs/qshift_fb3_plan_v1/OWNER_REVIEW_WAIVER.md`).
  - DB8 stays VOID under its original Section 8; its retained numerical result stays NO ADVANCE.
  - CF2 stays NOT CONFIRMED.
  - FB2 is development evidence only.
  - There is no experimental GO.

## What was built (plan section 3)

### A. The runner (P3's, copied; module names kept so a diff against `outputs/qshift_p3_runner/` shows each change)

| Change | Where | Tests |
|---|---|---|
| **The step runs in its own process** (`step_child.py`, started per episode by `study_p2.IsolatedStep`). It is sent only the partitions newly visible at t, and the list of every visible key. It checks role, lag and labels, and that the visible set equals the runner's. Then it builds a fresh read-only View of copies. Its state stays in that process. This closes P3's declared `sys._getframe` limit. | `study_p2.py`, `step_child.py` | `test_16_step_cannot_reach_the_runners_rows`: a stack-walking step finds the runner's rows in process, and none when guarded |
| **Full replay at admission, in parallel; the run's close re-runs the steps without re-decoding.** The archived predictions are fed back in frozen order, and the counts must match. | `study_p2.replay_episode`, `archived_predictions`, `full_replays`, `check_evidence` | `test_13` (admission refuses a prediction that differs from the frozen decoder, and writes no output), `test_replay_modes` |
| **An optional `reference` entry.** ORACLE's key comes from the runner, beside the controller's keys, and may not overlap them. | `study_p2.run_steps`, `reference_of` | `test_17`, `test_18` |
| **The step process re-checks at close.** It re-runs the environment and origin checks over every loaded module, so modules imported lazily are checked too. Replay workers check before and after. | `step_child.serve`, `study_p2._full_replay` | `test_19` |
| **Per-partition scores** (`{"totals", "partitions"}`) | `scorer2.score_episode` | `test_01`, the scorer unit test |
| **The 8 P3 survivor tests, carried over**, plus **2 new tests** for the two survivors P3 left untested. Each new test swaps `PLAN.json` and `ATTEMPT.json` together during a guarded run, then pins the refusal: "the broker drew from another plan" (`broker_manifest_plan`) or "the bound plan differs from the run's" (`worker_plan_digest`). | `tests/test_survivors.py`, `tests/fake_swap.py`, `tests/fake_swap_import.py` | themselves |
| **Mutation re-run** with P3's harness: P3's 30 mutants plus 13 for the new checks: 40 of 43 killed, 3 equivalent | `outputs/qshift_fb3_mutation_v1/` | `MUTATION_REPORT.md` |

### B. The FB3 study module

| File | What it does |
|---|---|
| `fb3_config.py` | FB2's configuration, unchanged, with FB3's panels, the `fb3:` seed namespace and the arm list (W0F, ID, IDK3, IDK2, IDK, AD3, STATIC, A_nominal, ORACLE) |
| `select_fb3.py` → `SELECTION_FB3.json` | Panels of 16, 12 and 12, new relative to FB1 and FB2. U_OUT4 skipped two classes whose decoders do not build. |
| `fb3_study.py` | P3's entry points. The controller is FB2's episode loop with its lines marked `# FB2`, blind to the truth (`truth_sup = None`; in FB2 the truth fed only correctness diagnostics). Also: lags 1/1, the ORACLE reference, decoders in an LRU cache, and `key_identity` and `preflight` (P1-11). |
| `fb3_reconstruct.py` | P1-08: recomputes the alarm block and every IDK3, IDK2 and IDK key independently from the trace, checks the fixed arms and ORACLE, and checks the schema. Admission refuses on any difference. |
| `fb3_analyze.py` | FB2's criteria B1–B4, unchanged. Plus:<ul><li>F07: any failure of the primary stops the line;</li><li>F05: estimands written out, and an episode bootstrap interval for B1 that is reported only;</li><li>F04: the AD3, STATIC and A_nominal comparators;</li><li>F08: the OFF veto and action-time correctness reported apart.</li></ul> |
| `prepare_fb3.py` (Stage 3; not run) | Fresh `qshift-fb3:dev` seeds screened against FB2's chain, DB8, FB1 and FB2 (union 56,888). It writes the runner's seed book (`screened` = the 38 chain files the runner re-counts; all 38 re-count exactly), `FB3_PARAMS.json` (parameter seeds under `seeds`, so later screens count them) and `FB3_IDENTITY.json`. |
| `fidelity_fb3.py` (Stage 2; **not run, needs approval**) | Three episodes through FB3's own entry points and the runner's `run_steps`: FB2 dev RX_e1, then DB6 dev BB_e0 and U_e0, each on its historical seeds.<ul><li>Per scored block it compares FIDELITY_ARMS' keys, errors and archive bits (F03: the DB6 records hold no ID arms, so those episodes compare W0F, AD3, STATIC, A_nominal and ORACLE, and the check asserts that coverage).</li><li>It also compares seeds, alarms, the alarm block, L and the identification log, and runs the reconstruction.</li><li>U_e0 must use an identification.</li><li>It traces every repository input.</li></ul> |
| `freeze_fb3.py` (Stage 3; not run) | Builds `FB3_FREEZE.json` with `study_p2.make_freeze`. See below. |

### Found during the build

- **The controller starts a second process.** FB2's `Ident` (`fb2_core`) starts `outputs/qshift_fb2/ident_child.py`, which imports ADAPT3 stage B's frozen code from its own path. So the step process has a child.
  - The freeze includes that process's inputs: `ident_child.py`, ADAPT3B_FREEZE.json's files, that freeze and its thresholds. They are the same set FB2 froze.
  - They are hash-checked at bind. That process's own imports are **not origin-checked** (a declared limit).
- **`fb2_core` loads `outputs/qshift_adapt2/features.py` by file path.** It never enters `sys.modules`, so the runner's origin check cannot see it. Discovery therefore records every repository file opened, `.py` files included.
- **The import roots are discovered, not listed.**
  - A child process imports everything the runner, the step process and the study can load (lazy imports included), and builds the controller and two decoders.
  - A second child starts from exactly the discovered roots, as `launch_p2.setup` does, and must load every module from the same file (the chain has two modules named `contract`).
  - Result: 17 roots and 53 modules; the roots are a fixed point.
  - Modules the controller loads only on real data come from the Stage 2 traced inputs, which the freeze requires (`all_pass` must be true).
- **Limits** for the freeze (to confirm at Stage 3): 48 h, 12 GiB job memory, 20 GiB disk, 10 GiB free, 6 workers. The machine has 15 GB of RAM and 16 threads. FB2 ran 72 episodes in about 12.5 h at 6 workers.

## Response to the second-pass review

The response is in `SECOND_PASS_REVIEW.md`: no blocker, and all five should-fix findings are fixed.

## Timing (revised after the review)

- **Run:** ≈16 h.
  - 72 episodes at 6 workers take ≈12.5 h, as in FB2, plus ≈13% for decoding once per arm.
  - The run's close replays in parallel without decoding, adding ≈2 h.
- **Admission:** ≈20 h for a full parallel replay with decoding.

Both are under the 48 h limit. Peak memory is to be measured in Stage 2.

## Stage 2 needs (when approved)

- **Local archives, which are not committed:**
  - FB2's dev archive for RX_e1;
  - DB6's dev archives for BB_e0 and U_e0.

  Each is bound to its committed record by SHA-256 before any sampling.
- **About 1.5 h of wall time:** three episodes in parallel, at FB2's measured 4,300–6,200 s each.

## Test results (2026-12-02, no sampling)

- **The full suite:** `tests.test_runner`, `tests.test_guard_p2`, `tests.test_survivors` and `tests.test_fb3`. It ran 83 tests in 5,013 s. 82 passed.
  - The one failure was `test_source`: the suite's own logs in `work/` hold Windows line endings and local paths.
  - The logs were moved out of the package, and `test_source` then passed. Logs are now written outside the package.
- **Mutation run:** 40 of 43 mutants killed and 3 equivalent. All of P3's 30 are killed. Details are in `outputs/qshift_fb3_mutation_v1/MUTATION_REPORT.md`.
- **Two tests added after the mutation run** (each passes, and kills its mutant):
  - `UnitTests.test_step_process_sends_labels_only_for_calibration` (new);
  - an extra-prediction case in `test_replay_modes`.

  The full suite was not re-run after these test-only additions.

## Stage 2 fidelity result (2026-12-02, owner-approved)

- **Command:** `fidelity_fb3.py`, run with the local FB2 and DB6 dev archives. Each archive was bound to its committed record by SHA-256 before any sampling.
- **Result:** **`all_pass: true`**, written to `FIDELITY_FB3.json` (write-once).

| Episode | Arms compared | Checks | Time |
|---|---|---|---|
| FB2 dev RX_e1 | all 9 | coverage, blocks, seeds, keys, errors, archive bits, reconstruction, alarms, identifications: all pass | 3,273 s |
| DB6 dev BB_e0 | W0F, AD3, STATIC, A_nominal, ORACLE | coverage, blocks, seeds, keys, errors, archive bits, reconstruction: all pass | 2,977 s |
| DB6 dev U_e0 | same as BB_e0 | the same checks, plus uses an identification: all pass | 3,205 s |

- **Traced inputs:** 68 repository files, recorded for the freeze.
- **What the episodes exercised:** the real controller ran through the step process.
- **Not exercised:** the guard, broker and ledger with the real study, which need the Stage 3 freeze.
- **Not measured:** peak memory.
- **Scope:** development fidelity only. It is not experimental evidence.


## Stages 4 and 5 (2026-12-03 to 12-05)

- **Run:** attempt 2 (freeze `13e97bc`, 4 workers, 20 GiB) succeeded, with 72/72 episodes in 25.7 h and a peak of 17.0 GiB. Attempt 1 is in `STAGE4_ATTEMPT1.md`.
- **Admission:** passed in about 20 h.
- **Analysis:** twice byte-identical, and equal to the admitted result.
- **Verdict:** NO ADVANCE (IDK3 fails B1, 0.28 < 0.50). See `FB3_RESULTS.md`.
