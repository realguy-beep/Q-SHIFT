# BP+OSD 80% target, Step D: development selection (protocol)

**Committed before any Step D sample.** This protocol implements `DESIGN_PLAN_DRAFT.md`, which the owner approved on 2026-11-30 ("Approve the plan"). That approval covers this protocol, the code, the tests, a fake-sampler run and a rehearsal. **It does not authorize Step D sampling.** `run_dev.py dev` and `dev_jobs.sample("dev", …)` refuse to run until `DEV_AUTHORIZATION.json` exists. That file is written only after the owner approves Step D, and it quotes that approval.

## Conditions (`t80_contract.py`)

| ID | Burst family | Base p | Frozen tuned comparator | Frozen L2s prior |
|---|---|---:|---|---:|
| main | scaled_v1 | 0.003 | correlated PyMatching, q_dec 0.0025 | 0.01 |
| P2 | scaled_v1 | 0.002 | correlated PyMatching, q_dec 0.0025 | 0.0025 |
| P4 | scaled_v1 | 0.004 | correlated PyMatching, q_dec 0.0025 | 0.005 |
| F2 | centre_row | 0.003 | correlated PyMatching, q_dec 0.0175 | 0.01 |

- All conditions use d=5, 5 rounds, `model_v14` with gate_p = measurement_p = p, and q ∈ {0, 0.01, 0.02}.
- The tests check that these values equal the dashboard showcase presets.
- They also check that the L2s settings equal the frozen robustness study's decoder.

## Decoders

- **Tuned** (the frozen comparator) and **A_nominal** (standard PyMatching): built exactly as in the showcase.
- **L2s** (the control): the published `LdpcBPOSD` class unchanged, at the frozen prior. The tests check its predictions are identical to a direct `LdpcBPOSD` call.
- **Candidates:** ldpc 2.4.1 on the same undecomposed hypergraph DEM, with the same prediction rule. Each is crossed with the prior grid {0.0025, 0.005, 0.01, 0.02}.

| ID | Settings |
|---|---|
| K1 | product-sum, serial, max_iter 50, OSD-CS order 30 |
| K2 | product-sum, serial, max_iter 200, OSD-CS order 10 |
| K3 | product-sum, serial, max_iter 200, OSD-CS order 30 |
| K4 | minimum-sum (scaling 0.625), serial, max_iter 200, OSD-CS order 30 |

### Amendment A1 (before any data): K5 removed

The plan's K5 was `BpLsdDecoder`, product-sum, serial, max_iter 50, LSD-CS order 10.

- **The crash:** on fake-sampler shots of this DEM, ldpc 2.4.1 corrupted the heap and killed the process (Windows 0xc0000374). LSD-CS and LSD-E at orders 1 to 8 survived the same 30 shots, and order 0 ran without error.
- **Why it can't stay:** because the crash depends on the data, no order above 0 can be called safe. A crash mid-run would break Step D.
- **What changed:** K5 is kept in `t80_contract.EXCLUDED` for the record and is not run.
- **When:** this was found while testing, before any real or rehearsal sample. No other part of the menu changed.

### Amendment A2 (after the rehearsal, before any Step D sample): over-cap candidates are not decoded

The rehearsal measured these costs (`REHEARSAL_COST.json`, 8 workers running at once):

| Decoder | ms per shot |
|---|---:|
| L2s | 15.8 |
| K1 | 16.0 |
| K2 | 46.4 |
| K3 | 46.5 |
| K4 | 21.0 |

- **Why skip:** K2 and K3 exceed the pre-registered 25 ms cap, so selection step 3 makes them ineligible whatever their errors. Step D therefore does not decode them.
- **Result:** decode jobs drop from 204 to 108, and the projected Step D wall time drops from about 7 hours to about 2 hours.
- **Recording:** `DEV_SELECTION.json` records them as `"run": false` with this reason.
- **Basis:** this applies the pre-registered rule to the pre-registered cost measurement. It uses no Step D data.

## Sampling

- **Shots:** 30,000 labeled shots per (condition, q), one stim sampler call each. That is 12 calls and **360,000 development shots**. They are never reused for evaluation.
- **Seeds:** `DEV_SEEDS.json`, namespace `qshift-t80:dev:2026-11-30`, with a separate rehearsal namespace. Seeds were screened against 89,826 values from 101 files:
  - every standard seed inventory, through the full FB2 chain and `FB2_SEEDS.json`;
  - an integer-token scan of the 63 tracked seed-related JSON files in other formats.

  Files whose path names a seal, hidden commitment or commit are never opened. The tests re-run the screen and require zero overlap.
- **Storage:** detectors and observables are saved bit-packed in git-ignored `work/`. Each job also records the archive's SHA-256, which every decode checks before reading.

## Jobs

- **Sample jobs:** 12. Each draws its shots and decodes the tuned and A_nominal arms.
- **Decode jobs:** 108, which is 12 × (L2s + 2 candidates × 4 priors), after amendment A2. The rehearsal and the fake run decode all 204.
- **Execution:** at most 8 at once. Every output is written once, and reruns are refused.
- **Projected cost:** about 59,000 CPU-seconds, which is about 2 hours of wall time on 8 workers. This uses rehearsal timings that were already taken under 8-way contention.

## Selection (`dev_aggregate.py`, applied once)

1. **Prior per (candidate, condition):** the Step 0 rule.
   - A prior is eligible if its q=0 errors are ≤ 1.10 × the tuned comparator's q=0 errors.
   - Among eligible priors, the one with the fewest nonzero-q errors is selected; ties go to the smaller prior.
   - If no prior is eligible, the candidate fails the guard in that condition.
2. **Reductions:**
   - Condition reduction = 1 − (candidate nonzero errors ÷ tuned nonzero errors). The q=0.01 and 0.02 conditions have equal shots, so this equals the equal-weight mean LER ratio.
   - Overall reduction = the equal-weight mean over the four conditions.
   - L2s's overall reduction is computed the same way at its frozen priors.
3. **Eligible candidate:** passes the guard in every condition, and its cost is ≤ 25 ms per shot. Cost is the mean over conditions, q and priors measured in the rehearsal (`REHEARSAL_COST.json`), which is committed before Step D.
4. **Selected:** the eligible candidate with the highest overall reduction. Ties go to the cheaper candidate.
5. **Decision:**
   - **STOP: NO ELIGIBLE CANDIDATE:** no candidate is eligible.
   - **STOP: NO MEANINGFUL IMPROVEMENT:** the selected candidate beats L2s's overall reduction by less than 5 percentage points. No evaluation sampling follows.
   - **PROCEED TO FREEZE:** otherwise. Evaluation still needs its own owner approval.
6. **Output:** `DEV_SELECTION.json`, written once and committed before any evaluation seed is drawn.

Selection is in-sample on development shots. This is disclosed, and it is why Step E uses fresh seeds.

## Verification before Step D

- **Unit and pipeline tests** (`tests/test_t80.py`) cover:
  - contract equality with the showcase and the frozen decoder;
  - seed completeness, disjointness and screening;
  - every candidate decoding, and the guards;
  - the selection rules on synthetic records: proceed, stop on margin, guard and cost ineligibility, tie-break;
  - refusal of dev mode without authorization;
  - a full fake-sampler run of all 216 jobs, twice: deterministic selection, write-once, shot-archive tamper and error-bit tamper detection.
- **Rehearsal:** 300 shots per (condition, q) on rehearsal seeds, run through every job, then aggregated. This is not data. Its only use is `REHEARSAL_COST.json`, the per-candidate cost used by the 25 ms cap.
