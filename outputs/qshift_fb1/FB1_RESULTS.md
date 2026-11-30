# FB1-dev results

**Decision under PROTOCOL_FB1.md section 4: NO ADVANCE.** ID passes B1, B2 and B3 and fails B4 (in-bank harm). The line does not stop: B4 alone failed and there is no harm failure on unknown drift. No other ID arm passes all four, so none may be proposed in its place.

This is a development study. It is not a confirmation, and nothing here is a GO.

## Run
- One run of 72 episodes on the frozen commit `963d22270`. It ran from 2026-11-26T12:07:31Z to 2026-11-27T00:40:33Z with 6 workers.
- All 72 jobs ended with return code 0. There were no reruns and the state is `ready_for_analysis`.
- **The owner waived the protocol's requirement for Codex's review of v11's lifecycle**, in the words "Waive, run 72 eps".
- The run-limits guard (v11 P1) was not used. It lives on an unmerged local branch.
- The analysis was run twice, into `results/analysis1` and `results/analysis2`. The two `ANALYSIS.json` files are byte-identical, SHA-256 `3588c51e55f34e76f05747e4b9bddc5ce7cce5ac2c9059b268e475ba42401796`.
- Records, status and journal are in `results/dev`. The archives (9.5 MB) stay local in `work/dev`; each record carries its archive's SHA-256.
- One author (Claude). There was no independent review.

## Criteria (errors; d = arm − W0F)
| | ID | ID2 | ID_HOLD | ID_OFF |
|---|---|---|---|---|
| **B1** U_IN gain / gap (needs ≥ 0.50, sign p ≤ 0.05) | 191/258 = 0.74, p = 0.00026 ✔ | 0.47 ✘ | 0.74 ✔ | 0.74 ✔ |
| **B2** U_OUT4 pooled / worst ep / worst block | 0 / 0 / 0 ✔ | ✔ | +152 / +94 / +12 ✘ | −818 / +87 / +12 ✘ |
| **B2** U_OUT5 | 0 / 0 / 0 ✔ | ✔ | +1 ✘ | −1,761 / +9 / +5 ✔ |
| **B3** U_NEAR pooled / worst ep | −1,232 / −101 ✔ | −778 ✔ | ✔ | ✔ |
| **B4** in-bank pooled / worst ep (needs ≤ 0 / ≤ 24) | **+691 / +173 ✘** | +680 / +173 ✘ | ✘ | ✘ |
| B4 N_C, N_OFF pooled | 0, 0 | 0, 0 | 0, 0 | 0, 0 |

Errors by panel:

| panel | W0F | ORACLE | ID |
|---|---|---|---|
| U_IN | 632 | 374 | 441 |
| U_NEAR | 1,410 | 173 | 178 |
| U_OUT4 | 2,095 | 251 | 2,095 |
| U_OUT5 | 3,377 | 218 | 3,377 |
| in-bank | 865 | 528 | 1,556 |

## What the identification did
- **Naming was nearly always right.** 123 of 128 in-bank identifications were right, as were 37 of 37 on U_IN and 22 of 22 on U_NEAR.
- **R1 rejected almost everything outside the class list.** On U_OUT4 and U_OUT5, 59 of 62 identifications were rejected. The 3 accepted were on rows still in the pre-change bank state A, and named A. Every rejection fell back to W0F, so ID equalled W0F there.
- **Wrong acceptances:** all five were in-bank, on OFF rows, and named a single-qubit class: class 8 three times (BA_e1, BA_e2, BB_e0), and class 421 at L1 and L2 in RX_e0.

## Where the in-bank harm came from (post hoc; `results/POSTHOC_FB1.json`)
The harm is not misidentification. It comes from **holding a correct OFF verdict across an unannounced return of the burst**:
- After a burst ends, ID rightly names OFF and switches to the OFF decoder. W0F keeps the bank decoder, which costs nothing on OFF rows.
- When the same burst returns, the alarm comes one block late. In that block ID decodes with the OFF decoder and loses heavily, up to 57 errors in one block.
- Held OFF keys during a burst cost +325 in BA, +265 in RX and +98 in AA. Holding OFF during OFF blocks saved only about 25 in total.
- RX_e0's remaining +54 is the same mechanism, through the wrongly named class 421.

Replaying two rules on these episodes gives exact errors, because each block uses a key that ID or W0F actually decoded on the same rows. The rules are: "never adopt bank:OFF (keep W0F's key)" and "use ID's key only for the first H blocks after its alarm".

| H | no-OFF | U_IN share | in-bank pooled / worst ep | worst block |
|---|---|---|---|---|
| 2 | yes | 0.43 | −14 / +1 | +1 |
| **3** | **yes** | **0.59** | **−18 / +1** | **+1** |
| 4 | yes | 0.72 | +34 / +50 | +54 |
| ∞ | yes | 0.74 | +22 / +50 | +54 |
| ∞ | no (= ID) | 0.74 | +691 / +173 | +66 |

These variants were chosen after looking at FB1, from 12 replays. They are hypotheses for a fresh-seed study and say nothing about FB1's decision. The B1 margin at H = 3 (0.59 against 0.50) is thin.

## Limits
- 72 episodes, with 2–4 per in-bank schedule. The in-bank result rests on BA, RX and AA (8 episodes).
- One author, no independent review, and the Codex review was waived.
- The ID_OFF arm's large pooled gains on U_OUT4/5 come with worst episodes of +87 and +9 errors. It fails B2 on U_OUT4.
- DB8 remains VOID under its original Section 8. The retained descriptive numerical result remains NO ADVANCE. CF2 remains NOT CONFIRMED.
