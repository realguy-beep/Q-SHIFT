# ADAPT3 stage B build notes

Built under the owner's "Build stage B". **Not run; no row sampled from any circuit.** Sampling needs the owner's separate approval, given by typing the freeze hash. One author (Claude) for protocol, code and tests; no independent review.

- **Tests:** 17 for stage B (30 with stage A) pass. They use random bits, exact model means of the bank states, synthetic tables and fake runs that replace Stim with random bits. Ten deliberate faults each fail a named check: OFF covariance used for the class's own, one q dropped, max for min, a rejected class counted as accepted, a strict threshold, the R0 score used for R1, R2 ignoring its templates, T scaled by 1e-7, only one q evaluated, and the OFF model used for a named class.
- **Speed.** A feature that no burst error flips keeps the OFF covariance once each feature is divided by its burst mean factor. Those rows are factored once per named class, and each q needs only the flipped block. The result equals the full model to about 1e-13 on random vectors. In the run, 20 samples are checked against the full model and a general solve (1e-9). Worst case 13.4 minutes (TIMING_B.json, random vectors), well inside the 1-hour cap.
- **Sampler.** The run reuses ADAPT2's frozen sampler child. Its lock variable is named `ADAPT2_APPROVED` but carries **this** freeze's hash. Seeds use the prefix `qshift-adapt3` and are checked to be disjoint from ADAPT2's. f and q_X are drawn by SHA-256 with the same prefix.
- **The freeze requires stage A's committed READING to be GO.**

## Choices the protocol left open (fixed here, before any sample)
1. "Any class accepted" for OUT5 and OUT4 counts OFF as accepted (as ADAPT2 did), so it is stricter.
2. R2 shares R1's τ. Its weight-4 templates are scored with Σ₀ on ADAPT2's six candidate strengths. R2 reports no OUT4 line.
3. In "without the weakest strength", τ is unchanged and only burst samples at q = 0.008 are dropped; NULL stays whole.
4. Reading: `SUPPORTED` needs all five criteria. `reject_line_stops` is true if C3 or C3b fails. `evaluable` is C1.
5. OFF has one model, so its T has no q.
6. F0 is computed for R0, R1 and R2 and changes nothing.
