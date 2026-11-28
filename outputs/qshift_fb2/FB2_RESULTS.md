# FB2-dev results

**Decision under PROTOCOL_FB2.md section 4: ADVANCE.** IDK3, the primary arm, passes B1, B2, B3 and B4.

This is a development result. It is not a confirmation and not a GO.
- What ADVANCE permits (§4): drafting, for the owner's approval, a plan to open HELD as rivals, then a confirmatory study with fresh classes. Nothing has been drafted or opened.
- DB8 remains VOID under its original Section 8. The retained descriptive numerical result remains NO ADVANCE. CF2 remains NOT CONFIRMED.

## Run
- **Gate and freeze.** The fidelity gate passed on all three episodes (`FIDELITY.json`). The build was frozen at commit `c812b44dd`.
- **First attempt, stopped by the owner.**
  - It started on 2026-11-27 at 11:50Z.
  - The owner ended it after 18 of 72 episodes, to sleep, and asked for a rerun ("rerun the 72 ep single i terminated it").
  - The run tooling allows one attempt per directory and cannot resume. The stopped attempt is kept in `work/dev_attempt1_owner_stopped`, unanalysed. Its records were never read for any result.
  - The protocol's "void on failure, no rerun" covers a failure of the run. This stop was the owner's own decision, not a failure, so the attempt was restarted in full on the owner's instruction. Disclosed here.
- **Attempt of record.**
  - It ran on the same frozen commit with 6 workers, from 2026-11-28T00:41:43Z to 2026-11-28T19:14:16Z.
  - The laptop slept for about 3.5 h on critical battery (10:43 to 14:10 IST). The workers paused and resumed.
  - All 72 jobs ended with return code 0. There were no reruns and the state is `ready_for_analysis`.
- **Analysis.** It ran twice, into `results/analysis1` and `results/analysis2`. The two `ANALYSIS.json` files are byte-identical, SHA-256 `e558165cd26bf18e0a9b8da5e3c5342839314a1b13963b6c976d6a81952828fd`.
- **Files.** Records, status and journal are in `results/dev`. The archives (9.5 MB) stay local in `work/dev`.
- **Review.** One author (Claude), with no independent review. The run was authorised in advance by the owner.

## Criteria (errors; d = arm − W0F)
| | **IDK3** (primary) | IDK2 | IDK | ID (FB1's arm) |
|---|---|---|---|---|
| **B1** U_IN gain / gap (needs ≥ 0.50, sign p ≤ 0.05) | **140/199 = 0.70, p = 3.1e-5 ✔** | 108/199 = 0.54, p = 6.1e-5 ✔ | 159/199 = 0.80 ✔ | 0.80 ✔ |
| **B2** U_OUT4, U_OUT5 pooled / worst ep / worst block | **0 / 0 / 0 on both ✔** | ✔ | ✔ | ✔ |
| **B3** U_NEAR pooled / worst ep | **−895 / −42 ✔** | −833 ✔ | −1,045 ✔ | −1,045 ✔ |
| **B4** in-bank pooled / worst ep (needs ≤ 0 / ≤ 24) | **−8 / 0 ✔** | −4 / 0 ✔ | −15 / 0 ✔ | **+432 / +233 ✘** |
| B4 N_C, N_OFF pooled | 0, 0 | 0, 0 | 0, 0 | 0, 0 |

On U_IN, IDK3 beat W0F in 15 of 16 episodes and tied in 1.

Errors by panel:

| panel | W0F | ORACLE | IDK3 | IDK | ID |
|---|---|---|---|---|---|
| U_IN | 489 | 290 | 349 | 330 | 330 |
| U_NEAR | 1,232 | 176 | 337 | 187 | 187 |
| U_OUT4 | 3,278 | 244 | 3,278 | 3,278 | 3,278 |
| U_OUT5 | 3,124 | 234 | 3,124 | 3,124 | 3,124 |
| in-bank (24 ep) | 826 | 534 | 818 | 811 | 1,258 |

## What this shows
- **The fix worked on fresh data.** On new seeds and 40 new U classes, FB1's ID arm failed B4 again (+432 in-bank, worst episode +233), with the same harm in BA (+337) and RX (+118). Both restrictions removed that harm: IDK3, IDK2 and IDK all tie or beat W0F in every in-bank episode.
- **The rule's B1 margin held up.** On FB1 the rule replayed to a share of 0.59. Here it is 0.70.
- **IDK (no expiry, no OFF) did better than IDK3 on every panel here.** It passes all four criteria. Under §4, though, an alternative may be proposed only when the primary fails B1 or B4, and IDK3 passed, so IDK is reported only. On FB1's replay IDK had a worst in-bank block of +54, which is why H = 3 was chosen.
- **In-bank, the IDK arms mostly fall back to W0F.** They tie W0F in 22 of 24 episodes, and gain only in S4 (−8). ID's real in-bank gains in AB and BB (−25, −21) are given up with the harm.
- **Naming.** Every identification FB2 accepted was right; there was no wrong acceptance in any panel. Outside the class list, R1 accepted 8 of 64 identifications, all on rows still in A before onset, named A (4 alarms × L1, L2). It rejected the rest. Every rejection fell back to W0F, and all arms equal W0F on U_OUT4 and U_OUT5.

## Limits
- **The rule was chosen after looking at FB1.** FB2 is its first and only test: a development study on 72 episodes.
- **The in-bank result is a no-harm result.** The arm gives W0F's errors there, not better ones.
- **Everything FB1 could not show still applies:** one distance, one noise strength, onsets from A only, and one look-alike (X09).
- **Process.** The run was restarted once after the owner stopped it. There was one author, no independent review, and Codex never reviewed v11's lifecycle.
