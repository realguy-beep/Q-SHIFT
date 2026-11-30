# ADAPT3 stage B results

Freeze `b85240183`. One sampled run, approved by the owner ("Run stage B"): 2,197 samples, 35.2 million detector rows, 107 s, peak 1.06 GB under an 8 GB cap. Every check passed: journal, seeds and row counts; T for 20 samples against the full model and a general solve (1e-9); identification by ADAPT2's slow path; covariance against the full exact model; zero at exact means. Two analyses (540 s and 511 s, peak 2.46 GB) are byte-identical (`REPEAT_HASHES_B.json`). Development evidence, identification only. One author (Claude), **no independent review**. DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED.

## Predeclared reading (R1, F1, one block): **SUPPORTED**

| # | Criterion | Counts | 95% bound | Rule | Pass |
|---|---|---|---|---|---|
| C1 | IN: right class, accepted | 414 of 418 | lower 97.8% | ≥ 90% | yes |
| C2 | IN: wrong class accepted | 0 of 418 | upper 0.7% | ≤ 3% | yes |
| C3 | OUT5: accepted as some class | 2 of 400 | upper 1.6% | ≤ 10% | yes |
| C3b | **OUT4: accepted as some class** | **35 of 764** | **upper 6.0%** | ≤ 10% | yes |
| C4 | NULL: wrong class accepted | 4 of 200 | upper 4.5% | ≤ 5% | yes, narrowly |

The calibrated threshold is τ = 2,385. The theoretical one is 2,293; stage A's post hoc table said C3b needed τ below about 2,550. Removing q = 0.008 changes no pass (C3b upper 5.9%). SUPPORTED permits drafting a fallback and controller study, nothing more (protocol section 6).

## Comparison on the same samples (reported; changes nothing)

| F1, one block | R0 (ADAPT2's rule) | R1 | R2 |
|---|---|---|---|
| IN right and accepted | 415 | 414 | 414 |
| OUT5 accepted | 11 | 2 | 2 |
| OUT4 accepted | 113 (upper 17.1%, fails) | **35** | (not evaluated) |
| NULL wrong accepted | 5 (upper 5.2%, fails) | 4 | 4 |

- R0 here reproduces ADAPT2's failure on fresh weight-4 seeds (113 of 764 against 126 of 764).
- R2 adds nothing over R1 at one block on these samples.
- **Two blocks, R1:** IN 418/418, OUT5 1/400, OUT4 12/764, NULL 0 wrong.
- **F0** (single detectors) fails C2, C3, C3b and C4 under every rule at one block. The pair features carry the result.
- **OUT4 accepted by strength (R1):** 14 of 258 at q = 0.008, 11 of 256 at 0.010, 10 of 250 at 0.013.

## What to watch
1. **NULL is the narrow pass.** All four errors are OFF streams (no burst) named as a weight-3 class and accepted: 4 of 100 OFF streams. A controller would switch for no reason that often after one block. At two blocks there were 0 of 200.
2. Accepted outside bursts are named as some catalogue class, never OFF. A controller that trusts the name would use a wrong decoder for them (35 of 764 at one block).
3. The best strength sits at the top of the grid, 0.020, for 677 of 764 OUT4 and 384 of 400 OUT5 samples, but also for 97 of 418 IN samples. That is not explained here.

## Limits
- **Missing rivals:** HELD's classes are not rivals, so naming and acceptance are optimistic.
- **Not tested:** X09-like near neighbours, weights above 5, bursts outside q 0.008–0.013 and f 0.94–1.07, and changes from states other than A.
- **Simplified setting:** the state before the change is taken as known and the alarm as given.
- **Threshold transfer:** τ is calibrated on SEEN classes and applied to others.
- **Nothing downstream:** no decoding, error, harm, flip or real-time cost is measured.
- **Not blind:** the covariance change was prompted by ADAPT2's results.
- **Calibrated threshold:** the reject threshold is set from the CAL samples of this same run, as the protocol says, and is not a fixed constant.

## Files
`results/runB1` (journal, START, DONE, child.log) and `results/analysisB1` are committed. `stats.jsonl` and `results/analysisB2` stay local; their SHA-256 values are in `REPEAT_HASHES_B.json`. Raw rows were not stored; each is reproducible from its seed, and its hash is in the journal.
