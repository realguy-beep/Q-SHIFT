# FB3 results: NO ADVANCE (B1 fails), the line stops

**Development study; Claude's own work, not independently reviewed.** This is the fresh replication of FB2's primary rule (IDK3) that ruling A requires, run under `../qshift_fb3_plan_v1/FB3_BUILD_PLAN_DRAFT.md`, §1 and §4.

## Decision

**IDK3 fails B1 and passes B2, B3 and B4.**
- Under §1 any failure stops the line (F07).
- No other arm passes B1.
- FB2's ADVANCE is **not replicated**. FB2 stays development evidence only.

| | **IDK3** (primary) | IDK2 | IDK | ID |
|---|---|---|---|---|
| **B1** U_IN gain / gap (needs ≥ 0.50 and sign p ≤ 0.05) | **96/340 = 0.28, p = 3.1e-5 ✘** | 61/340 = 0.18 ✘ | 115/340 = 0.34 ✘ | 115/340 = 0.34 ✘ |
| **B2** U_OUT4 / U_OUT5 pooled | **−97 / 0 ✔** | −97 / 0 ✔ | −218 / 0 ✔ | −218 / 0 ✔ |
| **B3** U_NEAR pooled / worst episode | **−684 / −41 ✔** | −672 ✔ | −691 ✔ | −691 ✔ |
| **B4** in-bank pooled / worst episode | **−7 / 0 ✔** | −5 / 0 ✔ | −18 / 0 ✔ | +617 / +210 ✘ |
| B4 N_C, N_OFF pooled | 0, 0 | 0, 0 | 0, 0 | 0, −4 |

d = arm errors − W0F errors over blocks 6–29. Negative means fewer errors than W0F.

**B1 share for IDK3, episode bootstrap (reported only):** 0.10–0.74.

For comparison, FB2 had IDK3 at 140/199 = 0.70.

## What it means

- **IDK3 never makes things worse here.** It does no harm on any panel.
- **It helps in a consistent direction.** It wins every untied U_IN episode (p = 3.1e-5).
- **It closes only 28% of the gap to ORACLE, against the 50% required.**
- The adaptive "re-learns when the burst moves" line therefore **does not become a headline** (gate G1). It stays a development result with this stated limit.

## Integrity

| Check | Result |
|---|---|
| Run | 72/72 episodes, one attempt (attempt 2; see `STAGE4_ATTEMPT1.md`). Guard state ok, outcome succeeded, peak job memory 17.0 GiB of 20 GiB, 25.7 h. |
| Admission | Full parallel replay with re-decoding, under its own guard, about 20 h. Every archived prediction matched the frozen decoder, and the independent reconstruction agreed. |
| Analysis | Re-run twice on the admitted records and scores, outside the guard. Both runs are byte-identical to each other and to the admitted result (345,304 bytes). |

## Files

`results/a2/` holds:
- the run records (`RUN`, `START`, `CLOSE`, `journal.jsonl`);
- per-episode `record.json` and `COMMIT.json`;
- the admission output `FB3_ADMISSION.json`;
- both guard logs.

The per-episode `archive.npz` files (112 MB) are kept locally only, as FB2's were. Their hashes are bound in the run records.
