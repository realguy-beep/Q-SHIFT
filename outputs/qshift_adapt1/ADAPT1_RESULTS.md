# ADAPT1 stage 1 results

Freeze 5445ac91c, protocol with A1 (accepted by the owner's "Run ADAPT1"). Analytic, no sampling, HELD closed, X09 not a truth. Two runs, 1,488 s and 1,573 s, peak 1.57 GB under a Windows cap of 8 GB; **all ten result files byte-identical** (`REPEAT_HASHES.json`). One author, **no independent review**. DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED.

## Predeclared reading: **GO (at one block)**

F1, q_X = 0.01, background within 5%, 418 DESIGN classes of weight 1-3, MISS ≤ 0.05:

| | 1 block | 2 blocks | 3 blocks |
|---|---|---|---|
| **F1, local pairs (the reading)** | **417** | **418** | 418 |
| F0, single detectors | **0** | 385 | 418 |

GO permits drafting a sampled development study. **It is not evidence that a controller, or even the classifier, works.** The one class failing at one block is (42, 51).

## Other counts (F1, DESIGN)

| | 1 block | 2 blocks |
|---|---|---|
| q_X = 0.005 | 394 | 418 |
| q_X = 0.02 | 418 | 418 |
| q_X = 0.01, background 10% off also | 417 | 418 |

SEEN without X09 (83): 83 at one block for q_X = 0.01, 73 for 0.005. MISS at one block for E and V06, f = 1: 0.0016 and 0.0013 (F0: 0.24 and 0.28). Median MISS over DESIGN at one block: 0.0015 (F1), 0.57 (F0).

**Reading the F0 row.** MISS is a union bound and is loose, so "0 of 418" does not mean that single detectors fail 100% of the time. The comparison is of the same bound for two feature sets.

## Limits

1. **Gaussian index.** Pair counts are small, MISS below 10⁻³ is not trusted, and ROB1 found that an exact test can disagree with Gaussian results. The single-detector sanity check passed (20 of 20) but says nothing about pairs.
2. **Optimistic:** HELD rivals are missing (about half of the catalogue); candidates use the true q grid; the alarm is taken as given; the background is known up to the stated factor.
3. Candidates at the same q values as the truths. Strengths off the grid were not tried.
4. All 200 weight-4 DESIGN bursts are nearer to some catalogue class than to OFF, so **a classifier with no reject rule would name a wrong class for every one of them**. No reject rule was tested.
5. Not blind (protocol section 3). Says nothing about flips, harm, drift or hardware.

## Next

A sampled identification study (ADAPT2) is drafted on its own branch. It does not decode and needs the owner's approval to sample.
