# ADAPT1 protocol: can a never-seen burst be identified in 1-2 blocks instead of 3-4?

**Status: draft for the owner's approval. Nothing is built or computed.** Stage 1 is analytic: no sampler is compiled. "build ADAPT1", "run ADAPT1 stage 1" and anything after it are separate approvals. Not independently reviewed.

DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED. CF2 and U_NEAR (X09) are not used for any choice here. HELD stays closed. No seal, HIDDEN_COMMITMENT file or `R6_*` record is read.

## 1. The problem, and where it comes from

Read from the code and from the published DB6-dev and DB8-dev records (U_E, U_FAR, U_OUT). DB8 is void, so its numbers are descriptive only.

| Step after an unknown burst starts (block 0) | What happens |
|---|---|
| Block 0 | W0F cannot know yet (it uses earlier blocks only). DB8: 92 errors above ORACLE in 32 episodes |
| Block 1 | The change alarm has fired in every one of the 34 episodes. **Detection is not slow** |
| Blocks 1-3 | 270 further errors above ORACLE. The plausible set is empty in all episodes from block 2. W0F then uses the learner, which still fits **the last six blocks, across the alarm** (`ad2.estimate(dets[t-6:t])`), so it mostly returns the old class |
| Block 4 | the learner has enough new blocks and the excess ends for E |

Blocks 0-3 hold 362 of 377 excess errors. A perfect identification after one block could save at most 270 (72%) of them; block 0 is out of reach without latency.

**The obvious fix has failed before.** AD3's Phase 1 screen ran the same learner on the new segment only: exactly learned / flagged, 1 block 1% / 69%; 2 blocks 25% / 68%; 3 blocks 60% / 36%. No length qualified. ADAPT1 does not repeat it.

**Hypothesis for why it failed** (untested): with 2,000-6,000 rows the learner refits the background on each window and flags on 4-sigma residuals of single detectors. The background was already well measured before the alarm, and the pair information is discarded.

## 2. Question

Q1. In principle, with the background carried over from before the alarm, do 1, 2 or 3 blocks of 2,000 detector rows identify the new burst's class among the catalogue?
Q2. How much of that comes from local pairs (F1) over single detectors (F0)?
Q3. Does it survive a background that moved by 5-10%, or a burst of unknown strength?

Identification only: the observable flip of a class with both flips needs labels and is not studied here.

## 3. Disclosure

The problem was found by looking at DB6/DB8 development errors, after IDENT1 and ROB1 were read. The idea is therefore not blind, and a stage 1 pass cannot count as evidence that a controller works. IDENT1 and ROB1 suggest that pairs carry information under approximate tests; ROB1's exact test did not support IDENT1's rejection numbers. Stage 1 here is also approximate. Every number in it is an index, not an error rate.

## 4. Set-up (stage 1, analytic)

- **Model:** ROB1's exact circuit model (`model.py`, strict Stim mode), parity moments, additive bursts. p₀ = 0.003.
- **Truths:** DESIGN and SEEN classes of weight 1-3 (418 and the SEEN ones), at q_X ∈ {0.005, 0.01, 0.02}. X09's class is excluded from truths and from the headline.
- **Candidates:** the same DESIGN and SEEN classes at each q in {0.005, 0.01, 0.02}, plus OFF. **HELD classes are not computed**, so roughly half of the catalogue's rivals are missing and every result is optimistic. A pass must later be repeated on the complete catalogue, which needs approval to open HELD.
- **Data:** n = 2,000·L rows, L ∈ {1, 2, 3}, features F0 (120) or F1 (2,138), n rows independent.
- **Background mismatch:** truth background p₀·f, f ∈ {0.90, 0.95, 1.00, 1.05, 1.10}; candidates always use p₀. f = 1 models a perfect carry-over; p̂ in the few post-change records inspected was 0.4-4% high; the carried-over value has not been measured.

**Score.** For feature means z, candidate c (class, q) with model mean μ_c, the score is (z − μ_c)ᵀ Σ₀⁻¹ (z − μ_c), with Σ₀ the OFF covariance at p₀ (the same for all c, so that it is linear in z). The class with the lowest score wins.

**Index.** For a true class k (with q_X and f), and each own-class candidate o: the chance that a rival r beats o is Φ(−m / sd), where w = Σ₀⁻¹(μ_r − μ_o), m = wᵀ((μ_r + μ_o)/2 − μ_true), sd² = wᵀΣ_true w / n. If m ≤ 0 the chance is at least one half.
MISS(k) = min over own candidates o of Σ over rivals r of those chances, capped at 1.
By the union bound MISS is an upper bound under the Gaussian approximation. The Gaussian tails are not trusted below 10⁻³ and rates are never quoted.

**Comparator.** AD3's published 1% / 25% / 60%, for four bursts and a different measure. It is context, not a test.

## 5. Predeclared reading (weight 1-3 DESIGN, q_X = 0.01, F1, f ∈ {0.95, 1, 1.05}; a class passes if MISS ≤ 0.05 at **every** f)

| | GO | PARTIAL | NO-GO |
|---|---|---|---|
| Classes passing at L = 1 | ≥ 377 of 418 | 209-376 | ≤ 208 |
| Classes passing at L = 2 | ≥ 377 of 418 | 209-376 | ≤ 208 |

- **GO** at L = 1: a protocol for a sampled development study may be *drafted*. GO only at L = 2: the same, with L = 2 as the target.
- **PARTIAL:** list failing classes; no sampled study drafted from it alone.
- **NO-GO at L = 1 and L = 2:** identification in two blocks is not available from this information, whatever the learner. The line stops, and the next idea must be a **safe fallback** (what to decode with while unknown), not faster identification.
- The same counts are reported, and change no reading, for F0, q_X 0.005 and 0.02, f = 0.90 and 1.10, L = 3, SEEN, and OFF as a candidate.
- **E and V06 are in SEEN and reported by name. X09 is not reported.**

Why 5%: AD3's own rule for a usable segment was at least 95% learned. The index is an upper bound on misses under a Gaussian approximation, so a failure of the bound is not proof of failure.

**Not in scope.** Any accept/reject rule for bursts outside the catalogue, which is the U_OUT case (a weight-4 support). Stage 1 reports, descriptively, for weight-4 DESIGN classes (first 200 by ROB1's hash) how often their nearest catalogue class is closer than OFF, as a reminder that a learner must also be able to say "none". No threshold is set from this.

## 6. Checks before results are read (stop if any fails)

| Check | Rule |
|---|---|
| No sampling; HELD closed; X09's class absent from truths | assertions |
| Pair score | for 20 random (truth, o, r), m and sd equal a brute-force two-class calculation to 1e-10 relative |
| Toy | on a 4-detector toy with 3 classes, Φ index against exact multinomial enumeration at n = 40: within a factor of 2 where the exact chance exceeds 1e-3 |
| Limit | f = 1, n → 10⁶: MISS < 1e-6 for classes with distinct means |
| Broken versions | the wrong sign of m, dropped rivals, and use of Σ_true in place of Σ₀ in w must each fail a check |
| Repeatability | two byte-identical runs |
| Gaussian sanity | 20 (truth, rival) SEEN pairs: one-feature binomial tail against Φ within a factor of 2, reported (not a stop) |

## 7. Stage 2 (not designed here)

If stage 1 is GO, the sampled study would compare, on fresh seeds and fresh unknown supports chosen by rule before sampling: the current learner, a carried-background pair classifier with a reject option, and W0F. It must include a harm cap per episode and block, and near-neighbour unknowns that were not used for design. It must run under v11's lifecycle and the whole-run limits guard, after Codex has verified them. It needs its own protocol and approval.

## 8. Rules

New folder `outputs/qshift_adapt1/`, new branch. IDENT1 and ROB1 code is imported unchanged and hashed. Freeze before running; amendments name what they override; a failed check is kept. External limits 1 hour, 8 GB, enforced by a Windows job object, with the peak measured from inside. One run and one repeat only; any further run needs approval. No push, PR or merge without approval.

## 9. What stage 1 cannot show

That a causal controller works; harm; the flip; rates; classes outside DESIGN and SEEN; unknown bursts outside weight 1-3; correlated rows; drift within a block; hardware. Real errors in the last block before the alarm are ignored: the alarm is taken as given.

## 10. Decisions for the owner

1. The target: 5% per class, 377/209 cut-offs.
2. Whether to wait for Codex's review before the build. Recommended: at least review the index in section 4, which is the part most likely to be wrong.
3. Whether the safe-fallback idea should be explored in parallel now, rather than only after a NO-GO.
