# ADAPT3 protocol: a reject rule for bursts outside the catalogue

**Status: draft for the owner's approval. Nothing is built, computed or sampled.** Build, stage A and stage B are separate approvals. Not independently reviewed.

Development study, identification only. DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED. HELD stays closed. X09's class is never a truth or a calibration class. No seal, HIDDEN_COMMITMENT file or `R6_*` record is read.

## 1. Why

ADAPT2: one block named every one of 418 catalogue bursts, but 126 of 764 outside bursts were accepted (upper bound 18.9%, limit 10%). **The ADAPT2 rule stays unsupported whatever happens here.**

## 2. Disclosure

ADAPT2's results were read in full. Two things were learned from them and are used: accepted outside bursts are mostly the weakest (75 of 126 at q = 0.008), and the score of *correct* catalogue bursts has median 2,495 and 95th percentile about 3,030 at 2,138 features, where a correct covariance and Gaussian means would give about 2,138 ± 65. No threshold, constant or feature is fitted to ADAPT2's 764 outside samples, and they are not reused. **The change of covariance was prompted by the spread seen in ADAPT2, so this is not a blind idea**; it is a textbook correction, and stage B tests it on fresh samples.

## 3. The rule (fixed)

Identification is ADAPT2's, unchanged (carry, 502 classes, q grid, fixed Σ₀, n = 2,000·L rows). It names class c. Only the decision to accept changes:

- **R1 (primary).** Let Σ_c(q) be the covariance of class c at strength q and the carried background. Compute T = n · min over q of (z − μ_c(q))ᵀ Σ_c(q)⁻¹ (z − μ_c(q)), with q on a 13-point grid, 0.005 to 0.020 in steps of 0.00125. Reject ("none") if T > τ_L.
- **τ_L:** the ⌈0.99 (N + 1)⌉-th smallest T on fresh calibration samples, exactly ADAPT2's recipe. The theoretical value (χ² with 2,138 degrees of freedom) is reported beside it and never used.
- **R2 (secondary, reported).** As R1, and reject also if a weight-4 DESIGN class has a lower identification score than c. This uses DESIGN weight-4 models as "none" templates, so R2 is **not** evaluated on weight-4 truths.
- **R0 (reference).** ADAPT2's rule on the same samples.

The bound min over q is taken after identification, so it cannot change which class is named.

## 4. Stage A: analytic power, no sampling

For each outside class X and q_X ∈ {0.008, 0.010, 0.013} (f = 1): λ = n · min over accepted-class candidates c of min_q (μ_X − μ_c(q))ᵀ Σ_c(q)⁻¹ (μ_X − μ_c(q)). Predicted acceptance is the non-central χ² (2,138 d.f.) probability below the 99% point of χ²_2138, which assumes Gaussian means and Σ_X = Σ_c. Both assumptions are known to be wrong; this is a cheap filter, not evidence. (IDENT1's M2 and ROB1 show how far such numbers can be off.)

**Reading, L = 1, OUT5 (below) at q_X = 0.010:** GO to stage B if at least 90% of classes have predicted acceptance ≤ 5%; PARTIAL 50-90%; NO-GO below 50%. PARTIAL or NO-GO: **no sampling**; the report says the reject idea lacks power and the line turns to the fallback (section 8). At q_X = 0.008 the same counts are reported and change nothing.

## 5. Stage B: fresh samples

| Group | Truth | Count | Use |
|---|---|---|---|
| CAL | 83 SEEN weight 1-3 classes (not X09), 5 each | 415 | τ only |
| IN | 418 DESIGN weight 1-3 classes | 418 | C1, C2 |
| **OUT5** | 400 weight-5 classes that coincide with no class of weight 1-4; the first by SHA-256 of `qshift-adapt3:<sorted supports>` of all 1,196 such classes | 400 | **C3 (primary outside set; never computed or sampled before)** |
| OUT4 | 764 DESIGN weight-4 classes, new seeds | 764 | C3b |
| NULL | OFF 100, A 100 | 200 | C4 |

- The 1,196 was counted from structure only, before this draft. HELD refers to weight 1-4 classes; none of OUT5's is one. Weight-5 supports that share a HELD class are excluded by the rule above.
- Background f, strength q_X, seeds and limits as ADAPT2, with prefix `qshift-adapt3`. Sizes: 2,197 samples, 35.2 million rows, no decoding.

## 6. Predeclared reading (R1, F1, L = 1; exact one-sided Clopper-Pearson, 95%)

| # | Criterion | Rule |
|---|---|---|
| C1 | IN: right class and accepted | lower ≥ 0.90 |
| C2 | IN: wrong class accepted | upper ≤ 0.03 |
| C3 | **OUT5: any class accepted** | upper ≤ 0.10 |
| C3b | OUT4: any class accepted | upper ≤ 0.10 |
| C4 | NULL: wrong class accepted | upper ≤ 0.05 |

- **SUPPORTED** = all five. It permits drafting a fallback and controller study, nothing more.
- C3 or C3b fails: **not supported**; the reject line stops after this study. There is no ADAPT4 reject rule on the same catalogue and features without a new idea approved by the owner.
- Not evaluable if C1 fails: the rule rejects too much.
- Reported and changing nothing: L = 2, per-strength tables for every group, R0 and R2, F0, and the same table without the weakest strength (which cannot turn a failure into a pass).

## 7. Checks before results are read

ADAPT2's, plus: T equals a direct solve for 20 random pairs (1e-9); Σ_c(q) equals the full exact model for bank states (1e-10); the min over q equals a brute loop; T = 0 at exact means; broken versions (Σ₀ for Σ_c, one q dropped, max for min, rejected class still counted as accepted) each fail a named check; OUT5 shares no class with weights 1-4 and no HELD class is used; byte-identical repeated analysis. **One sampled run.**

## 8. What comes after, and why a reject rule alone is not enough

"None" only helps if the decoder then does something better than what it does now (W0F keeps a fixed key, `bank:A`, or the learner's stale class). That needs a fallback study with decoding and harm caps, and its own protocol. If ADAPT3 fails, the fallback study is the one remaining route for unknown noise.

## 9. Cost and limits

Stage A: OUT5 400 classes × 3 strengths × 503 candidates × 13 strengths; a full covariance per candidate is about 6,500 factorisations of 2,138 × 2,138 (0.3 s each, about 33 minutes), then reused. Stage B analysis: one factorisation per accepted named class and q. Re-timed on random matrices at the build; 1 hour and 8 GB each, by Windows job object; if over, stage A is restricted to the ten nearest candidates by Σ₀ score, declared here. v11's lifecycle is not used (no controller run); the run-limits guard is not verified by Codex.

## 10. What it cannot show

Errors, harm, flips, drift, missed alarms, unknown changes from a state other than A, the missing HELD rivals (so acceptance and naming are optimistic), weight above 5, near-neighbours of the kind X09 is to B, hardware.

## 11. Decisions for the owner

1. Approve the build and stage A (no sampling)? 2. The stop rule in section 6. 3. Whether Codex reviews first.
