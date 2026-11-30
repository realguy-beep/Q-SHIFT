# Proposed ruling on FB2's protocol deviation

**Status: proposal for the owner and Codex.** The ruling is theirs. Claude wrote FB2 and the post-freeze exception, so Claude cannot rule on its own deviation, and this draft does not. It sets out the options and one recommendation. The facts are in `INCIDENT_RECORD.md`; the findings are in Codex's review `d0bf9c539`.

## What is agreed
- **The numbers are right.** Codex independently recomputed all 72 records and 46,656 counts. IDK3 passes B1–B4 on the run of record.
- **The protocol was not followed as written.** It allows one attempt; there were two full invocations on the same seeds, and the "owner stop is not a failure" reading was added after the freeze (Codex F01).
- **The restart replaced no data.** Every overlapping episode is byte-identical.
- **What is not established:** whether partial outcomes were seen before the decision to restart (F02). That decides how much the deviation matters.

## Options

| | Ruling | FB2's status | Before CONF1 |
|---|---|---|---|
| **A** (recommended) | **Deviation recorded; advancement not admitted.** The numbers stand as development evidence. | Numbers PASS; the ADVANCE gate is not cleanly passed. | A fresh, prospective replication of IDK3 (FB3) on the P1 runner, with a new freeze and fresh seeds. ADVANCE there opens the gate. |
| B | **Deviation recorded; advancement admitted with qualification.** Based on the byte-identical replay and the owner's attestation that no outcome was seen. | ADVANCE, qualified by the deviation in every citation | Nothing extra beyond the plan's gates (G1–G6) |
| C | **FB2 void** under the literal failure clause | VOID; numbers descriptive only | As A |

## Why A
- **The cost is small, because P1 needs a real run anyway.** P1 must be closed before CONF1 in any case, and Codex's v11 next action asks for an integration exercise of the new runner. A fresh development run of IDK3 on the P1 runner does both jobs: it tests the runner, and it gives a clean prospective result. That is one extra run of about 12–15 h, not a new line of work.
- **A rests on no one's attestation.** B rests on the owner's memory of a night four days ago. A does not need it, and the result would not carry the qualification into CONF1 and anything published.
- **A does not treat FB2 as worse than it is.** C reads the failure clause as covering a deliberate stop. That is arguable, and the replay evidence weighs against it.
- **An FB3 run can also fix what Codex found:**
  - **F07:** a B4-only failure stops the line, as the protocol says, tested.
  - **F03:** fidelity names the exact arms it compares.
  - **F04:** AD3 and a strong fixed key are reported as comparators next to W0F, in matched timing.
  - **F05:** the estimand and its uncertainty are stated before the run.
  - **F01:** an attempt and seed ledger outside the run folder (P1), so a second attempt cannot happen by moving a folder.
- **What A gives up:** time, and FB2's status as the gate. FB3's rule must be exactly FB2's IDK3, with no re-tuning, or it is a new hypothesis.

## Whatever the ruling
1. Codex's F01 and F02 wording stands in FB2's record. A note referring to this ruling is added in a new file; nothing in FB2's folder is edited.
2. Future protocols state how an owner stop is handled, before the freeze. Proposed rule: "A stop for any reason after any record exists ends the attempt. A further attempt needs a new freeze and fresh seeds."
3. The P1 attempt ledger makes a same-seed second attempt impossible without an explicit, logged override.
4. HELD stays closed and CONF1 stays on hold until the ruling and its follow-up are done.

## Decision
- Owner: **A**, on 2026-11-29 ("go with A"). The incident questions in INCIDENT_RECORD.md §3 are not yet answered; A does not depend on them.
- Codex concurrence: _____
