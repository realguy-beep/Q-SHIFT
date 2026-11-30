# FB1 protocol: a controller that identifies a new burst after one block and falls back when it cannot

**Status: draft for the owner's approval. Nothing is built, sampled or decoded.** Build (with a fidelity gate), and the run, are separate approvals. Not independently reviewed. Development study, not confirmatory.

DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED and is not used for any choice. HELD stays closed. X09 (U_NEAR) is a safety gate only and is never used to choose anything. No seal, HIDDEN_COMMITMENT file or `R6_*` record is read.

## 1. Why, and what ADAPT3 left open

- **The problem.** In DB6/DB8 development records, W0F's excess errors on an unknown burst sat in blocks 0-3 (362 of 377). Block 0 cannot be saved without latency; blocks 1-3 (270) could be, if the new burst were named after one block. The learner fails because it fits the six blocks across the alarm.
- **ADAPT3 stage B** (sampled, fresh seeds, one author) supported rule R1 at one block of 2,000 rows: catalogue bursts named and accepted 414 of 418, weight-4 outside bursts accepted 35 of 764, weight-5 outside 2 of 400. No-burst streams were wrongly named 4 of 100.
- **What it did not measure**: decoding, errors, harm, the timing of a real alarm, a background carried from a real episode, and what to decode with after "none". FB1 measures these in the DB6 episode loop.

**Disclosure.** Written after reading DB6/DB8 development records, IDENT1, ROB1 and ADAPT1-3 in full. The arms and caps below copy DB8's where they exist. Nothing was fitted to FB1 data, which do not exist yet.

## 2. Arms (all causal: the key for block t uses rows of blocks before t only)

Let a be the first block at which W0F's AD3 alarm has fired (the alarm uses rows up to block a − 1). Then:

- **Carry.** p̂ is ADAPT2's carry, fitted to the 12,000 rows of blocks a − 7 … a − 2 against the model of the bank state of W0F's key in block a − 2 (OFF if that key is not a bank state).
- **Identify.** R1 (ADAPT3, frozen code and constants: 502 classes, the q grids, τ = 2,385 for one block and 2,428 for two) runs on block a − 1 for one block and on blocks a − 1 and a for two.
- **Key.** If R1 accepts a class c, the key is `class:c`, the L2 decoder built for c's representative support (its first lowest-weight support, as IDENT1's `targets`). For a bank state's class it is that bank key, and for OFF it is `bank:OFF`. If R1 says **none**, the arm's fallback applies.

| Arm | Block a | Blocks a + 1 … until the next alarm | Fallback after "none" |
|---|---|---|---|
| W0F | W0F | W0F | — |
| **ID** (primary) | one-block decision | two-block decision, then held | W0F's key, block by block |
| ID_HOLD | as ID | as ID | the key in use at block a − 1, held |
| ID_OFF | as ID | as ID | `bank:OFF` |
| ID2 | W0F's key | two-block decision, then held | W0F's key |
| ORACLE | the true support's decoder | | — |

- A later alarm restarts the arm at the new a. Before the first alarm, every ID arm uses W0F's key.
- "Held" means the class key is kept until the next alarm. **The learner is not consulted while a class key is held**, and this is part of what is tested.
- Classes whose weight-1-3 supports have both observable flips are decoded with the representative's flip. This is a known risk; it is measured, not avoided.
- The timing of a, the window of rows, and the ID arms' use of the alarm are read from DB6's code at the build. If they differ from this description, the build stops and the protocol is amended before any seed is used.

## 3. Panels (fresh `fb1:` seeds, p₀ background, burst strength 0.01 as in DB6)

| Panel | Episodes | Truth after onset (state A before, onset by DB1's U rule, 8-12) | Chosen by |
|---|---|---|---|
| **U_IN** | 16 | 16 different DESIGN weight-1-3 classes, not a bank state's | the first 16 by SHA-256 of `fb1:in:<sorted supports>` |
| **U_OUT4** | 12 | 12 weight-4 DESIGN classes | `fb1:out4:` hash, first 12 |
| **U_OUT5** | 12 | 12 weight-5 classes sharing no weight-1-4 class, **not** among ADAPT3's 400 | `fb1:out5:` hash, first 12 of the other 796 |
| U_NEAR | 8 | X09 (7, 14, 42) | as DB8; safety gate only |
| In-bank | 24 | DB6's generators: AA 2, AB 3, BA 3, BB 3, S1 2, S4 2, N_C 2, N_OFF 4, RX 3 | as DB6 |

- **Total: 72 episodes.** The truth's support is the class's first lowest-weight support. ORACLE decodes it.
- U_IN's classes were ADAPT2/3 IN truths. Their identification is not fresh; their decoding is.
- The DB6 arms run unchanged, so the loop is DB6's loop plus overlay lines only (tested, as DB8 was).

## 4. Outcomes and predeclared reading (ID, all 72 episodes; every value reported whatever the outcome)

The unit is the episode. d = ID − W0F errors over blocks 6-29. "Gap" = W0F − ORACLE over the same blocks.

| # | Criterion | Rule |
|---|---|---|
| B1 | gain on new catalogue bursts | U_IN: pooled (W0F − ID) ≥ **0.50 ×** pooled gap, **and** exact sign test of ID against W0F on non-tied U_IN episodes p ≤ 0.05 |
| B2 | no harm outside the catalogue | U_OUT4 and U_OUT5 each: pooled d ≤ 0; every episode d ≤ +12; every block ≤ +24 |
| B3 | no harm on a look-alike | U_NEAR: pooled d ≤ 0; every episode d ≤ +12 |
| B4 | no harm in the bank | in-bank: pooled d ≤ 0; every episode d ≤ +24; N_OFF and N_C each pooled d ≤ 0 |

- **ADVANCE = B1 ∧ B2 ∧ B3 ∧ B4.** It permits drafting a plan that opens HELD as rivals (its own approval) and, later, a confirmatory study. It is not confirmation.
- **B2 or B3 fails:** naming after one block causes harm that the fallback does not stop. The ID controller line stops after FB1, and no ID4 rule on the same catalogue is tried without a new idea the owner approves.
- **Only B1 fails:** safe but not useful at this size; reported, and the line stops.
- ID_HOLD, ID_OFF and ID2 are judged by the same table and reported. One can be proposed instead of ID only if it passes B1-B4 and ID fails **only** B1 or B4.
- Reported and changing nothing: per-panel tables, shot harm, wrong names per panel, how often the fallback fired, blocks 1-3 against block 4+, the both-flip classes, the carry's pick, and the onset table.
- The 0.50 is set from ADAPT1's arithmetic (at most 72% of the excess is reachable) with room for wrong names and the alarm's delay. It is not tuned.

## 5. Size and power (rough)

- **B1.** If R1 names right after one block as in ADAPT3 (99%), ID should match ORACLE from block a on. DB6 dev's excess was about 11 errors per unknown episode, about 8 after block 0, so 16 episodes would give about 130 reachable errors. A sign test needs at least 9 of 9 non-tied wins, or 12 of 14.
- **B2.** ADAPT3 accepted 4.6% of weight-4 outside bursts at one block and 1.6% at two. With 24 outside episodes, about 1 wrong held key is expected. Whether that one breaks the +12 episode cap depends on the decoder, which is the question.
- **Compute.** DB8 dev took about 420 s per episode, decoding five bank keys and many arms. FB1 decodes W0F, ORACLE and the ID arms' distinct keys, plus a class decoder built on first use. The estimate is 72 × 420 s ≈ **8.4 h**, re-timed at the build. A 54-episode option (U_IN 12, U_OUT4 9, U_OUT5 9, U_NEAR 6, in-bank 18) is about 6.3 h.

## 6. Build, fidelity and freeze (first approval)

1. New package `outputs/qshift_fb1/`, branch `claude/qshift-fb1-protocol`. The loop is DB8's `episode_job` plus overlay lines (source-identity tested). ADAPT2/3's rule code is imported unchanged and hash-checked against its freeze.
2. **Tests:**
   - the arm truth table (alarm, accept, none, a later alarm);
   - the carry window, with no row of block a or later;
   - causality: no arm reads block t's rows for block t's key;
   - panel selection reproduces;
   - class decoders build for every U_IN, U_OUT and NULL candidate;
   - criteria on hand-built records;
   - strict loading;
   - no seal, LF only, no absolute paths.
3. **Fidelity:** re-run DB6 dev BB_e0 and U_e0 with their seeds. Every DB6 arm's bits must match exactly, and ID must equal W0F before the first alarm. Otherwise stop.
4. **Freeze:** manifest, runtime, seeds (disjoint from every inventory, including ADAPT2/3's), and the decision constants.

## 7. Run (second approval)

- One attempt, from the frozen commit, under the run-limits guard (v11 P1).
- **ADAPT1 section 7 said a sampled controller study should run under v11's lifecycle after Codex has verified it. Codex has not.** The owner must either wait for that review or waive it explicitly for FB1.
- No record is opened until all episodes are done.
- A failure after any record is written makes FB1 void, and there is no fix-and-rerun.
- The analysis runs twice and must be byte-identical. Committed locally; pushed only on the owner's word.

## 8. What FB1 cannot show

- **Not covered:** confirmation, HELD rivals, real time, other distances or strengths, drift within a block, and hardware.
- **Unknowns:** only the classes chosen here are tested, and onsets are from state A only.
- **Narrow look-alike evidence:** U_NEAR is one look-alike.

## 9. Decisions for the owner

1. The rule set: arms, the 0.50 gain and the harm caps copied from DB8.
2. 72 episodes (about 8.4 h) or 54 (about 6.3 h).
3. Whether Codex reviews v11's lifecycle and this protocol before the run, or the waiver in section 7.
