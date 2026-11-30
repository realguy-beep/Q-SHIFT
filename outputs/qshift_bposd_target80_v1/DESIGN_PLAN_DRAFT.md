# d=5 BP+OSD improvement toward an 80% target (design plan draft)

**Status: DRAFT for owner review.** Nothing has been sampled. No sampling is authorized by this document. No seed has been drawn. No sealed or independent-test material is accessed, now or later, by this study. Existing frozen studies and their results are not changed.

## Question

Can a better-configured hypergraph BP+OSD decoder make **at least 80% fewer logical errors overall** than the frozen tuned (correlated) PyMatching comparator, across the four distance-5 settings shown in the dashboard showcase?

## Where we start (published, frozen)

The overall reduction is the equal-weight mean, over the four conditions, of each condition's co-primary reduction. The co-primary reduction is 1 − (candidate LER ÷ tuned LER), each averaged equally over q = 0.01 and 0.02.

| Condition | Burst family | Base p | Tuned comparator | Frozen L2s prior | Published reduction |
|---|---|---:|---|---:|---:|
| main | scaled_v1 | 0.003 | correlated PM, q_dec 0.0025 | 0.01 | 64.8% |
| P2 | scaled_v1 | 0.002 | correlated PM, q_dec 0.0025 | 0.0025 | 78.1% |
| P4 | scaled_v1 | 0.004 | correlated PM, q_dec 0.0025 | 0.005 | 56.8% |
| F2 | centre_row | 0.003 | correlated PM, q_dec 0.0175 | 0.01 | 20.9% |
| **Overall** | | | | | **55.2%** |

Sources: `outputs/qshift_scalable_decoder_eval_d5_phase2_v1` (main) and `outputs/qshift_d5_robustness_v1` (P2, P4, F2).

**80% is an ambitious target.** It needs every condition to improve, F2 most of all. For example, with main at 85%, P2 at 90% and P4 at 80%, F2 would still need 65%. The plan reports the result whether the target is met or not.

## Fixed design

- d=5, 5 rounds, `model_v14` with gate_p = measurement_p = p, and q ∈ {0, 0.01, 0.02}. The four conditions are as in the table.
- **The comparators are frozen.** The tuned PyMatching settings above are not re-selected, so the target is measured against the same baseline the showcase publishes.
- **The control is frozen L2s:** ldpc 2.4.1, product-sum, serial, max_iter 50, OSD-CS order 10, at each condition's frozen prior. It is re-run on the new shots.
- **The candidate menu is fixed now and is not extended after any data is seen.** All candidates use ldpc 2.4.1, which is already installed, on the same undecomposed hypergraph DEM.

| ID | Decoder | Settings |
|---|---|---|
| K1 | BpOsdDecoder | product-sum, serial, max_iter 50, OSD-CS order 30 |
| K2 | BpOsdDecoder | product-sum, serial, max_iter 200, OSD-CS order 10 |
| K3 | BpOsdDecoder | product-sum, serial, max_iter 200, OSD-CS order 30 |
| K4 | BpOsdDecoder | minimum-sum (scaling 0.625), serial, max_iter 200, OSD-CS order 30 |
| K5 | BpLsdDecoder | product-sum, serial, max_iter 50, LSD-CS order 10 |

  Each candidate is crossed with the static prior grid {0.0025, 0.005, 0.01, 0.02}, which is the same grid as the earlier studies.

## Step D: development selection (separate approval)

- **Shots:** 30,000 labeled shots per (condition, q), one sampler call each. That is 12 calls and **360,000 development shots**. These shots are never reused for evaluation.
- **Seeds:** a new namespace, screened against every earlier seed inventory before any draw.
- **Prior per (candidate, condition):** the earlier Step 0 rule. A prior is eligible if its q=0 errors are ≤ 1.10 × tuned PyMatching's q=0 errors. Among eligible priors, the one with the fewest nonzero-q errors is selected; ties go to the smaller prior.
- **Candidate:** one configuration is chosen for all four conditions. It is the candidate with the highest development overall reduction, among those that:
  - pass the q=0 guard in every condition; and
  - measure ≤ 25 ms per shot in the rehearsal.
  Ties go to the cheaper candidate.
- **Stop rule:** if the selected candidate does not beat frozen L2s's development overall reduction by at least 5 percentage points, the study stops after Step D. The result is reported as **NO MEANINGFUL IMPROVEMENT** and no evaluation sampling happens.
- **Output:** `DEV_SELECTION.json`, written once and committed before any evaluation seed is drawn.

Selection on development shots is in-sample. This is disclosed, and it is why evaluation uses fresh seeds.

## Step E: frozen evaluation (separate approval)

- **Shots:** per (condition, q), 24 independent roots × 8,334 shots = 200,016, matching the published studies. That is 4 × 3 × 200,016 = **2,400,192 shots in 288 sampler calls**.
- **Arms (identical rows within a condition):**
  - A_nominal (standard PyMatching), reported only;
  - tuned PyMatching (the frozen comparator);
  - frozen L2s (control);
  - the selected candidate.
- **Freeze:** source, configuration and seed hashes go in `EVAL_FREEZE.json` before any evaluation sample. A preflight from the rehearsal timings sets a hard wall budget, and the run must fit inside it. Expected cost is several hours of wall time on the 16-core machine; the preflight replaces that estimate with a measured one.

### Statistics

The bootstrap is root-paired, with 20,000 replicates and seeds fixed in the freeze. There is one primary quantity and one supporting quantity:

- **Primary:** the overall reduction of the candidate against tuned PyMatching, with a 95% interval.
- **Supporting:** the overall difference against frozen L2s, which shows whether the improvement over the published decoder is real.

### Outcome labels (fixed now)

- **TARGET MET:** the primary point estimate is ≥ 80%, the supporting interval lies entirely in favour of the candidate, and the q=0 safety check passes in every condition (candidate q=0 errors ≤ 1.10 × tuned).
- **IMPROVED, TARGET NOT MET:** the supporting interval lies entirely in favour of the candidate and safety passes, but the primary is below 80%.
- **NO IMPROVEMENT:** anything else.

There is no retry, no seed substitution and no change of label after the run. The result is reported, including per-condition numbers, whichever label applies.

## Verification and records

- **Before any real sample:** a fake-sampler pipeline and a small rehearsal on rehearsal seeds, as in the robustness study.
- **After the run:** an independent recount and a bit-identical re-decode of root 0 of every (condition, q) for all arms.
- **Committed:** protocol, seeds, freeze, `results_v1/` summaries and per-root tables. Raw archives stay in git-ignored `work/`.
- **Showcase:** it changes only after Step E. If the label is TARGET MET or IMPROVED, the showcase may add the new decoder as a further arm, with its frozen result and the same honest-limits text. The original published results stay as they are.

## Limits (stated in advance)

- Simulation only, d=5 only, synthetic weight-3 bursts. No hardware claim.
- The comparator is the frozen tuned PyMatching, not a newly re-selected one.
- Larger OSD/LSD orders cost more time per shot, and that cost is reported.
- A d=7 gain is not addressed. Earlier d=7 work found no gain over matching.

## Approvals needed, each separately

1. **This plan.** Then the Step D protocol, code and tests, a fake-sampler run and a rehearsal, all with no real data.
2. **Step D development sampling:** 360,000 shots.
3. **Step E evaluation sampling** after the freeze: 2,400,192 shots.
