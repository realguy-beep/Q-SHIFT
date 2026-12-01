# Decoder-class study, Step D′: development selection (protocol)

**Committed before any Step D′ decode.** This protocol implements `DESIGN_PLAN_DRAFT.md`, which the owner approved on 2026-12-01 ("Approve the plan"). That approval covers this protocol, the code, the tests, a fake-sampler run, the environment check and a rehearsal. **It does not authorize Step D′.** `dc_run.py dev` and `dc_jobs.decode("dev", …)` refuse to run until `DEV_AUTHORIZATION.json` exists. That file is written only after the owner approves Step D′, and it quotes that approval.

## Inputs (no new sampling)

- **Shots:** Step D′ decodes the target-80 Step D development shots: 30,000 per (condition, q), 360,000 in all. They are read from target-80's git-ignored `work/dev/`.
  - Each read checks the shot archive against the SHA-256 and seed recorded in target-80's `results/dev_json/*_sample.json`.
  - These shots already selected K4, so selection here is in-sample. This is disclosed, and it is why Step E uses fresh seeds.
- **Pinned target-80 files:** `DEV_SELECTION.json` (K4's priors and the L2s development reduction) and `REHEARSAL_COST.json` (K4's cost). They are pinned by SHA-256 in `dc_contract.py`.
- **Conditions, q values, prior grid and q=0 guard:** imported from `t80_contract.py` unchanged. The tests check this.

## Environment

- **Where it runs:** the existing belief-matching virtual environment from 2026-11-13 (Python 3.12.10, Stim 1.16.0, PyMatching 2.4.0, ldpc 2.4.1, BeliefMatching 0.2.0). Nothing new was installed. Its provenance is in `outputs/core_system_upgrade_ns2d_v1/NS2D_DEPENDENCY_PROVENANCE.md`.
- **Environment check (`ENV_CHECK.json`):** in this environment, tuned PyMatching, L2s and K4 re-decoded all 3,600 target-80 rehearsal shots. The error bits were identical to target-80's rehearsal in all 36 (condition, q, arm) cases.
- **Running check:** every Step D′ (condition, q) also re-decodes tuned PyMatching on the real development shots. The job fails unless the error bits equal target-80's recorded tuned bits.

## Decoders

| ID | Decoder | Settings |
|---|---|---|
| B1 | Belief-matching (`BeliefMatching.from_detector_error_model`) | product-sum BP, max_bp_iters 20, on the decomposed DEM (`model_v14.build_decomposed_dem`) at the burst prior |
| B2 | Belief-matching | product-sum BP, max_bp_iters 50 |
| V1 | Majority vote | tuned PyMatching, K4 at its frozen target-80 priors (main 0.0025, P2 0.005, P4 0.01, F2 0.005), and B1 at B1's selected prior |

- **Priors:** B1 and B2 are each decoded at every prior in {0.0025, 0.005, 0.01, 0.02}.
- **V1** is computed from saved error bits. All three members predict the same observable, so the majority of their error bits is the error of the majority prediction.

## Jobs

- **Decode jobs:** 108 = 12 (condition, q) × (1 tuned re-decode + 2 candidates × 4 priors).
- **Execution:** at most 8 at once. Every output is written once, and reruns are refused.
- **Projected cost:** belief-matching costs 1.4 to 2.4 ms per shot in the rehearsal, so about 15 to 30 minutes of wall time on 8 workers.

## Cost (rehearsal, `REHEARSAL_COST.json`, 8 workers at once)

| Decoder | ms per shot |
|---|---:|
| B1 | 1.4 |
| B2 | 2.4 |
| V1 (B1 + K4's target-80 rehearsal 21.0 + tuned) | 22.5 |

All three are under the 60 ms cap.

## Selection (`dc_aggregate.py`, applied once)

1. **Prior per (B1 or B2, condition):** the target-80 Step 0 rule. A prior is eligible if its q=0 errors are ≤ 1.10 × tuned q=0 errors; the eligible prior with the fewest nonzero-q errors wins; ties go to the smaller prior. If no prior is eligible, the candidate fails the guard in that condition.
2. **V1** uses B1's prior from step 1. It must pass the same q=0 guard on its own errors.
3. **Reductions:** condition reduction = 1 − (nonzero-q errors ÷ tuned nonzero-q errors). Overall = the equal-weight mean over the four conditions. L2s's overall is computed the same way, and in dev mode it must equal target-80's `DEV_SELECTION.json` (60.1%).
4. **Eligible:** passes the guard in every condition, and its rehearsal cost is ≤ 60 ms per shot.
5. **Selected:** the eligible candidate with the highest overall reduction. Ties go to the cheaper candidate.
6. **Decision:**
   - **STOP: NO ELIGIBLE CANDIDATE:** no candidate is eligible.
   - **STOP: NO MEANINGFUL IMPROVEMENT:** the selected candidate beats L2s's overall by less than 3 percentage points.
   - **PROCEED TO FREEZE:** otherwise. Step E still needs its own owner approval.
7. **Output:** `DEV_SELECTION.json`, written once and committed before any evaluation seed is drawn.

## Verification before Step D′

- **Tests** (`tests/test_dc.py`, 12, run in the belief-matching environment) cover:
  - contract equality with target-80, and the pinned inputs;
  - the environment check;
  - candidates decode, the prior grid is enforced, and the vote is a majority;
  - the selection rules on synthetic records: proceed, stop on margin, guard and cost ineligibility, V1's prior and guard, tie-break;
  - refusal of dev mode without authorization;
  - a full fake-sampler run, twice: deterministic selection, write-once, error-bit tamper and source-archive tamper detection.
- **Rehearsal:** every job on target-80's rehearsal shots (300 per condition and q). Its only use is `REHEARSAL_COST.json`. Its selection output stays in git-ignored `work/rehearse/` and is not data. With only a handful of errors per condition, it says nothing about which decoder is better.
