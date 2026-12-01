# d=5 decoder-class study toward a realistic 65% target (design plan draft)

**Status: draft for owner approval.** No sampling, decoding or tuning has been done for this study.

## Question

Can a different class of decoder (belief-matching, or a vote across decoders) reach an overall **65%** reduction in nonzero-q logical errors against the frozen tuned PyMatching? This is measured on the four showcase conditions, on fresh evaluation shots.

## Why 65%, not 80%

The target-80 study stopped at Step D (`outputs/qshift_bposd_target80_v1/DEV_SELECTION.json`). Its development counts also bound what any decoder can do on this measure.

- **The floor:** the nonzero-q errors include ordinary circuit-noise errors that occur even at q = 0. Even a decoder that removed every burst error would keep about twice its own q = 0 error count.
- **The ceiling:** using the lowest q = 0 count of any Step D decoder as that floor gives the following.

| Condition | Tuned nonzero-q errors | Best q=0 errors | Ceiling | Best so far (dev) |
|---|---:|---:|---:|---:|
| main | 124 | 15 | 75.8% | 66.1% |
| P2 | 44 | 3 | 86.4% | 84.1% |
| P4 | 226 | 45 | 60.2% | 58.4% |
| F2 | 83 | 20 | 51.8% | 41.0% |
| **Overall** | | | **≈ 68.5%** | **61.8%** (K4) |

These are small counts, so the ceiling is approximate. 80% is out of reach. 65% needs most of the remaining burst errors removed, mostly in F2 and main. That's a stretch, but it's possible.

## Where we start (published or frozen)

- **Control L2s:** the published BP+OSD (product-sum, serial, max_iter 50, OSD-CS order 10) at its frozen priors. It reached 55.2% overall in the published showcase, and 60.1% on target-80 development shots.
- **Comparator:** tuned correlated PyMatching at the frozen q_dec, exactly as in the showcase and target-80.
- **K4:** minimum-sum BP+OSD, selected in target-80 Step D (61.8% dev). It is used here only as a vote member, at its frozen Step D priors.

## Fixed design

- **Conditions, model and q:** identical to target-80 (`t80_contract.CONDITIONS`): d=5, 5 rounds, `model_v14`, q ∈ {0, 0.01, 0.02}. The tests check the equality.
- **Measure:** as target-80. Condition reduction = 1 − (decoder nonzero-q errors ÷ tuned nonzero-q errors); overall = the equal-weight mean over the four conditions.
- **Safety check (q=0 guard):** a decoder's q=0 errors must be ≤ 1.10 × tuned q=0 errors, in every condition.
- **Cost cap:** **60 ms per shot**, measured in the rehearsal. This is higher than target-80's 25 ms because a vote runs three decoders; the cost is reported either way.
- **Environment:** the existing belief-matching virtual environment (`2026-11-13/qshift-ns2d-beliefmatching-integration/.venv`). It has Python 3.12.10, Stim 1.16.0, PyMatching 2.4.0, ldpc 2.4.1 and BeliefMatching 0.2.0 at the pinned upstream commit. **Nothing new is installed.**
  - The Stim and PyMatching versions equal the default environment's.
  - A test checks that L2s, K4 and tuned predictions in this environment are bit-identical to the default environment on the same shots.

### Candidate menu (fixed now; not extended after data)

| ID | Decoder | Settings |
|---|---|---|
| B1 | Belief-matching | product-sum BP, max_bp_iters 20 (upstream default), on the decomposed DEM at the burst prior |
| B2 | Belief-matching | product-sum BP, max_bp_iters 50 |
| V1 | Majority vote of three decoders | tuned PyMatching, K4 at its frozen Step D priors, and B1 at B1's selected prior |

- **Priors:** B1 and B2 are each crossed with the prior grid {0.0025, 0.005, 0.01, 0.02}, as in target-80.
- **V1** has no prior of its own. It is computed from the three members' saved predictions, so it costs no extra decoding beyond its members.
- **Excluded:**
  - BP+LSD: the ldpc 2.4.1 heap crash, target-80 amendment A1.
  - Neural decoders: they would need new training data and a training study.
  - Larger BP+OSD orders: these were covered by target-80.

## Step D′: development selection (separate approval)

- **Data:** the **existing target-80 Step D development shots** (360,000, in the git-ignored `work/dev/`, each checked against its recorded SHA-256).
  - **No new Stim sampling** is needed for development.
  - These shots were already used to select K4. Selecting again on them is in-sample, which is disclosed, and it is why Step E uses fresh seeds.
- **Jobs:** 12 (condition, q) × (B1 + B2) × 4 priors = 96 decodes. V1 is then computed from saved predictions.
- **Selection (applied once, written once to `DEV_SELECTION.json`):**
  1. **Prior per (candidate, condition):** the target-80 Step 0 rule. A prior is eligible if it passes the q=0 guard; the eligible prior with the fewest nonzero-q errors wins; ties go to the smaller prior.
  2. **Eligible candidate:** passes the guard in every condition, and its rehearsal cost is ≤ 60 ms per shot.
  3. **Selected:** the eligible candidate with the highest overall reduction; ties go to the cheaper candidate.
  4. **Decision:**
     - **PROCEED TO FREEZE** if the selected candidate beats L2s's development overall (60.1%) by **≥ 3 percentage points**, i.e. reaches ≥ 63.1%.
     - Otherwise **STOP: NO ELIGIBLE CANDIDATE** or **STOP: NO MEANINGFUL IMPROVEMENT**, and no evaluation sampling follows.

## Step E: frozen evaluation (separate approval)

- **Shots:** as target-80 planned. Per (condition, q), 24 independent roots × 8,334 = 200,016 shots, on fresh seeds screened against every seed inventory, including target-80's. That is **2,400,192 shots in 288 sampler calls**.
- **Arms (identical rows):** A_nominal (reported only), tuned (comparator), L2s (control), and the selected candidate. If V1 is selected, its members are decoded too.
- **Freeze:** source, configuration and seed hashes go in `EVAL_FREEZE.json` before any evaluation sample. A preflight sets a hard wall budget from rehearsal timings.
  - Rough expectation: up to about 5 hours on 8 workers if V1 is selected (K4 plus belief-matching plus L2s on every shot).
  - The preflight replaces this with a measured figure.

### Statistics

The bootstrap is root-paired, with 20,000 replicates and seeds fixed in the freeze.

- **Primary:** the overall reduction of the selected candidate against tuned PyMatching, with a 95% interval.
- **Supporting:** the overall difference against L2s.

### Outcome labels (fixed now)

- **TARGET MET:** the primary point estimate is ≥ 65%, the supporting interval lies entirely in favour of the candidate, and the q=0 guard passes in every condition.
- **IMPROVED, TARGET NOT MET:** the supporting interval lies entirely in favour of the candidate and the guard passes, but the primary is below 65%.
- **NO IMPROVEMENT:** anything else.

There is no retry, no seed substitution and no change of label after the run.

## Verification and records

- **Before any real decode:**
  - unit tests (contract equality, environment equality, candidates decode, guard and selection rules on synthetic records, write-once, refusal without authorization);
  - a fake-sampler pipeline run;
  - a rehearsal on rehearsal seeds for cost.
- **After Step E:** an independent recount and a bit-identical re-decode of root 0 of every (condition, q) for every arm.
- **Committed:** protocol, seeds, selection, freeze, summaries and per-root tables. Raw archives stay in git-ignored `work/`.
- **Showcase:** changes only after a TARGET MET or IMPROVED label. Then it may add the new decoder as a further arm. Published results stay as they are.

## Limits (stated in advance)

- Simulation only, d=5 only, synthetic weight-3 bursts. No hardware claim.
- The approximate 68.5% ceiling comes from small development counts, so the true ceiling could be a few points either way.
- Development reuses shots that already selected K4. Only Step E is a clean test.
- Belief-matching runs in a separate, existing environment. Its provenance is recorded in `outputs/core_system_upgrade_ns2d_v1/NS2D_DEPENDENCY_PROVENANCE.md`.

## Approvals needed, each separately

1. **This plan.** Then the protocol, code and tests, a fake-sampler run and a rehearsal, all with no real data.
2. **Step D′:** decoding the existing 360,000 target-80 development shots with B1 and B2. No new sampling.
3. **Step E evaluation sampling** after the freeze: 2,400,192 shots. Only if Step D′ says PROCEED.
