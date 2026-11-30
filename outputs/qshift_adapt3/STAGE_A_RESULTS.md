# ADAPT3 stage A results

Freeze commit 4e7332206. Analytic, **no row sampled**. Owner approved "Build, run stage A". Two runs (2,152 s and 2,234 s, peak 1.64 GB each, cap 8 GB), all JSON outputs byte-identical (`REPEAT_HASHES.json`). Stage A's checks passed; no direction was dropped. One author (Claude), no independent review. DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED.

## Predeclared reading: **GO to stage B** (400 of 400 OUT5 classes rejectable at q_X = 0.010, one block; needed 360)

| One block, F1 | q = 0.008 | q = 0.010 | q = 0.013 |
|---|---|---|---|
| OUT5 rejectable, of 400 | 395 | **400** | 400 |
| OUT5 mean predicted acceptance | 0.2% | 0.01% | 0.0% |
| OUT4 rejectable, of 764 (reported only) | 704 | 725 | 746 |
| OUT4 mean predicted acceptance | 4.1% | 2.2% | 1.0% |

GO permits asking for stage B sampling. It is **not evidence that the rule works**.

## Why this is weak evidence

1. **OUT5 is the easier outside set.** Its median distance at q = 0.010 is 2.7 times OUT4's (2,978 against 1,094). The filter read only OUT5, so it was close to certain to pass; that is a weakness of the protocol's filter.
2. **The theoretical threshold (2,293) is assumed.** The real one is calibrated. ADAPT2's was 3,399 for its different score, so its theoretical value was also much too low.
3. Gaussian means and the outside class sharing the accepted class's covariance are assumed; background f = 1 and the carried value exact.
4. Conservative: the minimum is over every catalogue class and OFF, not only the class that would be named.
5. Most nearest fits sit at the top of the strength grid, q = 0.020 (388 of 400 OUT5 and 675 of 764 OUT4 at q_X = 0.010). A wider grid would let outside bursts fit better. The grid stays fixed as declared; it is a limit of the rule.

## Added after seeing the result (post hoc; changes nothing)

Mean predicted acceptance over the three strengths if the calibrated threshold were larger:

| Threshold τ | OUT5 | OUT4 |
|---|---|---|
| 2,294 (theory) | 0.1% | 2.5% |
| 2,500 | 0.8% | 6.9% |
| 2,750 | 1.9% | 16.3% |
| 3,000 | 3.7% | 32.3% |
| 3,250 | 6.3% | 47.7% |

On this model C3b (OUT4, at most 10% at the upper bound) needs τ below roughly 2,550. **C3b, not C3, is the predicted point of failure**, and the whole question is whether the class's own covariance brings τ down that far. C3's result will be close to uninformative about weak near-catalogue bursts.

## Next

Stage B (code not written; 35.2 million rows, fresh seeds) needs its own approval. If C3b fails, the protocol's stop rule ends the reject line.

## Files

`results/run1` is committed; `results/run2` stays local (hashes in `REPEAT_HASHES.json`).
