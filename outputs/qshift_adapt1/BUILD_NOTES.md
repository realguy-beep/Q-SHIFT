# ADAPT1 build notes

Built on the owner's "Build ADAPT1". **Stage 1 is not run.** No index was computed for an unknown class: the tests use toys, random models and the four bank states. One author (Claude) for protocol, code and tests; no independent review.

- **Tests:** 14 pass, first time and after one change. Four deliberate faults each fail a check (sign of m twice, dropped rivals, another covariance in w). The last is a stand-in for "Σ_true in w".
- **Amendment A1 (proposed)** changes checks only: the planned toy needed about 10¹² cases. Running stage 1 accepts it.
- **Memory reading fixed.** The first timing read 10.06 GB under an 8 GB cap, most likely because a refused request was counted. With a per-process cap as well it reads 1.37 GB, the reading must not exceed the cap, and a test checks it against a known allocation. The process and its children are capped by Windows; the timer ends the process after one hour.
- **Cost** (`TIMING.json`, random matrices): about 41 minutes for F1, against a 60-minute limit. A run ended by the timer leaves only the progress log and needs a new approval.
- **Not covered before the run:** F1 end to end, the weight-4 description, repeatability.
- **Known weak points for a reviewer:** the union bound sums over rivals at all three strengths, so MISS can exceed the true chance several-fold; the fixed Σ₀ is not the covariance of any burst; HELD rivals are missing (optimistic); the Gaussian tails are unproven.
