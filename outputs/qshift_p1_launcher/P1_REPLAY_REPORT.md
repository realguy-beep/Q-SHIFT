# P1 part 5: replay evidence (ordered counts, decision trace, estimator bounds)

Status: built and tested on a sampler-free fake study with a toy controller. No Stim sampling, no sealed data, and no
study run. Claude wrote this; it is not an independent audit.

Addresses Codex v11 `MINIMUM_EVIDENCE_SCHEMA.md` A ("contradiction rejection") and B ("decision replay"), and
checklist item 3.

## What was added

- **Ordered detector counts** (`evidence.py`, `scorer.py`):
  - For every detector-only and calibration partition, the record's `evidence.counts` holds the per-detector counts
    of the archived rows, in detector order, with the row count.
  - The controller gets counts only through `Rows.counts(key)`, which computes them from the same array that is
    archived. Evaluation partitions have no counts.
  - The independent scorer recomputes the counts from the archive and requires them to match. This covers the FB2 gap
    "the per-block detector counts behind g are not saved".
- **The decision trace** (`replay.py`):
  - The job records every controller decision with `Trace.add(block, name, **values)`. Values are converted exactly
    to JSON, and a non-finite number is refused at once, inside the job. The record carries the result as `trace`.
  - The freeze declares, in a new `replay` field, each decision name and each bounded field's range:
    `{"decisions": {name: {field: [lo, hi]}}}`. It also names a frozen `replay` entry point.
- **Admission** (`study_p1.check_study`) requires, for every episode:
  - **Bounds:** the trace is well formed and in block order. Every decision is declared, every number is finite, and
    every bounded field is a number within its range (booleans are refused).
  - **Replay:** the study's frozen replay, re-run on the archived rows, reproduces the trace exactly. The comparison
    is type-strict and made after JSON. The replay's inputs (`replay.Inputs`) can read detector-only rows and counts,
    calibration rows and counts, and calibration labels. They cannot read any evaluation partition.
- **What these catch:**
  - A decision that used evaluation labels, rows that were never archived, or state carried over from another episode
    does not reproduce.
  - The bounds check catches a fitter that leaves its own parameter range. A replay with the same code would agree
    with such a fitter.

## Tests

- **Launcher suite:** 34 of 34 pass (2,874 s).
- **Guard suite:** 22 of 22 pass (63 s).

New in this part (each fault job draws its whole plan, then must fail admission or the job):

| Test | Fault | Caught by |
|---|---|---|
| test_20 | block 1's change statistic also adds the evaluation labels | replay differs at item 1 |
| test_21 | p_hat = 1.5 | bounds |
| test_22 | g = NaN | refused in the job ("not finite") |
| test_23 | an undeclared decision `secret` | "is not declared" |
| test_24 | the record flips a decision the controller did not make | replay differs at item 1 |
| test_25 | a recorded detector count is changed by one | scorer: "counts differ from the archived rows" |

- **Unit tests:**
  - `Inputs` refuses an evaluation partition's rows and labels, and a detector-only partition's labels.
  - `Rows.counts` refuses an evaluation partition.
  - `check_trace` refuses six kinds of bad trace.
  - `check_decisions` refuses four kinds of bad specification.
- **Success path:** `test_01` also checks that every admitted record carries its trace (3 blocks).
  Measured: 1.53 GiB peak job memory, 18 processes, 183 s.

## Limits

- **The replay is not independent of the study's code.** It runs the study's own frozen controller, so it shows only
  that the recorded decisions follow from the archived, role-allowed inputs, not that the controller is correct.
  An independent re-implementation is a review task. Codex's schema B lists the items it needs: g, fit, gf1, AD3
  matching, and the ordering and tie rules.
- **Exact equality assumes the frozen runtime:** the same code, numpy and CPU arithmetic. A replay on another machine
  could differ in the last bits of a float.
- **The FB3 controller isn't written in this form yet.** FB2's controller (the AD3 change test, the windowed E1T fit
  and learner, recall, the lookahead, gf1 and IDK3's key rule) must be written as one replayable step over
  `Rows`/`Inputs`. Its decision names and bounds (for example, the fitter's p and b grids) must go into the FB3
  freeze, and its replay cost must be measured (Codex says re-fitting dominates).
- **The bounds come from the study.** If its declared range is wrong, the check is wrong.
- Calibration labels are readable by the controller by design. The protocol must say which partitions are
  calibration.
