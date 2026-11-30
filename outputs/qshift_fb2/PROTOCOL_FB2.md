# FB2 protocol: identify after one block, but trust the name only near its alarm and never drop to OFF

**Status: authorised in advance by the owner.** The owner's words: after FB1 is done, "draft and run the next build without asking for any permission". Under that authority FB2 is drafted, built, frozen and run once, with no further approval. Not independently reviewed. Development study, not confirmatory. Nothing here is a GO.

DB8 remains VOID under its original Section 8. Retained descriptive numerical result remains NO ADVANCE. CF2 remains NOT CONFIRMED, and neither is used for any choice. HELD stays closed. X09 (U_NEAR) is a safety gate only. No seal, HIDDEN_COMMITMENT file or `R6_*` record is read.

## 1. Why

**FB1-dev result** (`../qshift_fb1/FB1_RESULTS.md`): NO ADVANCE. ID passed B1 (gain share 0.74, sign p = 0.00026), B2 (no harm on 24 outside episodes) and B3 (U_NEAR −1,232). It failed B4: in-bank pooled +691, worst episode +173. The protocol lets the line continue, because B4 alone failed.

**Cause** (post hoc, `../qshift_fb1/results/POSTHOC_FB1.json`):
- The harm is not wrong names; 123 of 128 in-bank names were right.
- After a burst ends, ID rightly names OFF and switches to the OFF decoder. W0F keeps the bank decoder, which costs almost nothing on OFF rows.
- When the burst comes back, the alarm is one block late, and in that block ID loses up to 57 errors. The only other in-bank loss (+54) is the same pattern, through a wrongly named weight-1 class held into a return.

**Rule tested here**, chosen from 12 exact replays on FB1's episodes:
- **ID's key is used only for its alarm block and the next two blocks (H = 3).**
- **ID never adopts `bank:OFF`.** Otherwise the arm uses W0F's key.

On FB1 the rule replays to a U_IN share of 0.59, in-bank −18 and worst block +1. **That number is selected, so it is not evidence; FB2 is the first test.** The B1 margin is thin (0.59 against 0.50), and FB2 may fail on it.

## 2. Arms (all causal; identification, carry, R1 and τ exactly as FB1, frozen code)

Let a be the latest alarm block, and let k_ID(t) be FB1's ID key (fallback W0F).

| Arm | Key at block t |
|---|---|
| W0F, ORACLE, DB6/DB8 arms | unchanged |
| ID | FB1's ID, unchanged (reference) |
| **IDK3** (primary) | k_ID(t) if a exists, t − a < 3 and k_ID(t) ≠ `bank:OFF`; else W0F's key |
| IDK2 | the same with t − a < 2 |
| IDK | the same with no expiry (never adopts OFF) |

- Every arm's key is ID's or W0F's, so no new decoder is built. The arms only add bookkeeping.
- The record's `fb1` fields keep FB1's names.

## 3. Panels (fresh `qshift-fb2:dev` seeds; 72 episodes, sizes as FB1)

| Panel | Episodes | Truth after onset (A before, onset 8-12) | Chosen by |
|---|---|---|---|
| **U_IN** | 16 | 16 DESIGN weight-1-3 non-bank classes, **none of FB1's 16** | first 16 by SHA-256 of `fb2:in:<sorted supports>` |
| **U_OUT4** | 12 | weight-4 DESIGN classes, none of FB1's 12 | `fb2:out4:` hash |
| **U_OUT5** | 12 | weight-5, not ADAPT3's 400 and not FB1's 12 | `fb2:out5:` hash |
| U_NEAR | 8 | X09 | as FB1; safety gate only |
| In-bank | 24 | DB6 generators: AA 2, AB 3, BA 3, BB 3, S1 2, S4 2, N_C 2, N_OFF 4, RX 3 | as FB1 |

New classes mean B1 is tested on bursts the rule never saw. Classes whose decoders do not build are skipped and recorded (none did in FB1).

## 4. Outcomes and predeclared reading (IDK3; unchanged from FB1)

d = arm − W0F errors over blocks 6-29. Gap = W0F − ORACLE.

| # | Rule |
|---|---|
| B1 | U_IN: pooled (W0F − IDK3) ≥ 0.50 × pooled gap, and the one-sided exact sign test gives p ≤ 0.05 |
| B2 | U_OUT4 and U_OUT5 each: pooled d ≤ 0, every episode ≤ +12, every block ≤ +24 |
| B3 | U_NEAR: pooled d ≤ 0, every episode ≤ +12 |
| B4 | in-bank: pooled d ≤ 0, every episode ≤ +24; N_OFF and N_C pooled each ≤ 0 |

**ADVANCE = B1 ∧ B2 ∧ B3 ∧ B4.**
- What ADVANCE permits: drafting, for the owner's approval, a plan to open HELD as rivals, then a confirmatory study with fresh classes. It is not a confirmation.
- **B2 or B3 fails:** the line stops.
- **Only B1 fails:** the H = 3 restriction costs too much. Reported, and the line stops.
- **Only B4 fails:** reported, and the line stops. A second post hoc patch would be fitting.
- ID, IDK2 and IDK are judged by the same table and reported. Any of them can be proposed instead only by the rule of FB1 §4: it passes all four and IDK3 fails only B1 or B4.
- Reported and changing nothing: the FB1 tables, ID's FB2 result (a fresh replication of FB1), and per-panel sources.

## 5. Build, fidelity, freeze

1. New package `outputs/qshift_fb2/`, branch `claude/qshift-fb2-protocol`. It is FB1's code with:
   - the arms of §2;
   - the selection of §3;
   - fresh seeds;
   - the loop source unchanged (DB8 plus FB1's marked lines, tested).
2. **Tests:**
   - FB1's tests carried over;
   - the IDK arm truth table (expiry, OFF, a re-alarm);
   - IDK3 equals the FB1 replay rule on FB1's committed records;
   - the selection excludes FB1's and ADAPT3's classes;
   - fresh seeds disjoint from every inventory, including FB1's.
3. **Fidelity:**
   - DB6 dev BB_e0 and U_e0 on DB6 seeds, every DB6 arm bit equal, as FB1;
   - **FB1 dev RX_e1 on FB1's seeds:** every arm in FB1's record (keys, errors, archive bits) is equal, and IDK3's errors equal the replay.
   - If any of these fail, stop.
4. **Freeze:** the manifest, runtime, seeds and decision constants.

## 6. Run

- One attempt of 72 episodes, from the frozen commit, 6 workers, about 12-13 h (FB1's run took 12.5 h; `TIMING.json`).
- Codex has not reviewed v11's lifecycle. The owner waived that for FB1, and authorised this run in advance.
- The run-limits guard (v11 P1) is not used.
- A failure after any record is written makes FB2 void, with no fix-and-rerun.
- The analysis runs twice and must be byte-identical. Results are committed locally only; nothing is pushed.

## 7. What FB2 cannot show

- The rule was chosen on FB1. FB2 tests it once, on new classes, with in-bank generators that are new draws of the same schedules.
- Everything FB1 could not show still applies: one distance, one strength, onsets from A only, and one look-alike.
