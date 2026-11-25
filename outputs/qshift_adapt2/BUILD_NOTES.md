# ADAPT2 build notes

Drafted and built under the owner's "run the next, don't ask". **Not run; no row sampled from any circuit.** One author (Claude) for protocol, code and tests; no independent review.

- **Tests:** 15 pass. Random bits, exact means of the bank states, and fake runs that replace Stim with random bits. Six deliberate faults each fail a check.
- **Sampling lock:** the parent blocks every sampler; the child refuses without the freeze hash, which the owner's approval supplies on the command line.
- **Size** (full catalogue, no sampling): rule built in 7 s, 0.03 s per classification, peak 1.98 GB. The second-path check first took 75 s per sample (50 minutes in all), so it now solves all candidates at once.
- **Not exercised:** the real sampler call, the full run and full analysis. The main risk is a fault that only real rows show; a stopped run is kept and needs a new approval.
- **For a reviewer:** the reject threshold is calibrated on SEEN classes and applied to others, pooled over strengths, so a stronger burst can be rejected more often; q_X = 0.010 is on the candidate grid; the known state A before the change is assumed.
