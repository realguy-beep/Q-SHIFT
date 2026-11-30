# ADAPT2 protocol: does fast identification work on sampled detector rows?

**Status: draft and build under the owner's standing "run the next, don't ask" of 2026-11-25. Sampling is not approved and has not happened.** It uses up fresh seeds, so it waits for the owner. The frozen code refuses to sample without the freeze hash being typed in. No independent review.

Development study, identification only: no decoding, no controller, no flips, no harm. DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED. HELD stays closed. X09's class is never a truth and never used for calibration. No seal, HIDDEN_COMMITMENT file or `R6_*` record is read.

## 1. Question and disclosure

ADAPT1 read GO on a Gaussian, optimistic index. Does a causal rule, given real sampled rows, (a) name the class of an unseen catalogue burst after one block, (b) say "none" for a burst outside the catalogue?

Written after reading IDENT1, ROB1, ADAPT1 and DB6/DB8 development errors. DESIGN classes were used in those analytic studies, but no row was ever sampled for this rule. Not a confirmatory study.

## 2. Rule (fixed)

1. **Carry.** Before the change the stream is in state A, 12,000 rows. p̂ = p₀·g with g the value in {0.85, 0.90, …, 1.15} whose exact A (q = 0.01) model has the smallest goodness-of-fit statistic on the 120 firing counts. (A is taken as identified, as the bank does.)
2. **Candidates.** OFF and the 502 DESIGN and SEEN classes of weight 1-3 at q ∈ {0.005, 0.0075, 0.01, 0.0125, 0.015, 0.02}, all at p̂. **HELD rivals are missing: optimistic.**
3. **Score.** F1 feature means z from the first 2,000·L rows after the change; s = (z − μ)ᵀ Σ₀⁻¹ (z − μ) with Σ₀ the OFF covariance at p₀. The lowest score names the class. F0 is run in the same way for comparison.
4. **Reject rule.** n·s of the winner above τ_L means "none". τ_L is the ⌈0.99 (N + 1)⌉-th smallest value on the calibration samples, separately for L = 1, 2.

## 3. Samples

| Group | Truth | Count | Used for |
|---|---|---|---|
| CAL | 83 SEEN weight 1-3 classes (not X09), 5 each | 415 | τ only |
| IN | 418 DESIGN weight 1-3 classes, 1 each | 418 | C1, C2 |
| OUT | 764 DESIGN weight-4 classes, 1 each | 764 | C3 |
| NULL | OFF 100, A 100 | 200 | C4 |

- **Background** f and burst strength q_X are drawn by SHA-256 of the sample name: f ∈ {0.94, 0.98, 1.03, 1.07}, q_X ∈ {0.008, 0.010, 0.013}. Values are mostly off the candidates' grids on purpose. NULL A uses q = 0.01. Pre-change state A uses q = 0.01 and the same f.
- **Seeds:** 62-bit, first 8 bytes of SHA-256 of `qshift-adapt2:<sample>:<part>`, at least 2³² and all distinct. The projects' earlier seeds are 32-bit numbers, so none can coincide. One draw per seed.
- Sampling uses the original circuits (not the DEPOLARIZE rewrite).
- Size: 1,797 samples × 16,000 rows = 28.8 million detector rows, no decoding.

## 4. Predeclared reading (L = 1, F1; exact one-sided Clopper-Pearson, 95%)

| # | Criterion | Rule |
|---|---|---|
| C1 | IN: right class and accepted | lower bound ≥ 0.90 |
| C2 | IN: wrong class accepted | upper bound ≤ 0.03 |
| C3 | OUT: any class accepted | upper bound ≤ 0.10 |
| C4 | NULL: a class other than the truth (OFF and A separately named) accepted | upper bound ≤ 0.05 |

- **IN_SUPPORTED** = C1 ∧ C2 ∧ C4. **OPEN_SET_SUPPORTED** = C3. **ADAPT2 supports fast identification only if both hold.**
- IN without OPEN: the classifier works on catalogue bursts but cannot say "none"; **it must not be used in a controller**, and the next work is the reject rule or a safe fallback.
- IN not supported: the analytic GO did not carry over. Report why.
- L = 2, F0, per-weight, per-f and per-q tables are reported and change nothing.
- If C1 fails at L = 1 and holds at L = 2 (with C2 and C4), that is reported as "two blocks" and changes nothing here.

## 5. Checks before reading

Freeze and input hashes; no HELD class; every intent has one confirmation and no sample is drawn twice; every seed distinct; row counts exact; 20 samples recomputed by a second, slow path; two analyses byte-identical. Not repeated sampling: **one run**; a run that stops is kept and reported, and a further run needs approval.

## 6. Limits and cost

Limits: 1 hour, 8 GB, by Windows job object. No decoding. The run and its journal live outside v11's lifecycle; the study is small, writes its own intents, and **is not a controller study**, but Codex has verified neither v11 nor this code.

## 7. What it cannot show

Anything about logical errors, harm, the flip, real-time cost, alarm misses, gradual drift, changes other than A → X, unknown bursts with q or p far from these, hardware, or the complete catalogue. The calibration classes and the test classes share the same support structure. Rows are independent by construction.

## 8. Decisions for the owner

1. Approve sampling (and seeds)? 2. The cut-offs. 3. Whether Codex reviews first (recommended).
