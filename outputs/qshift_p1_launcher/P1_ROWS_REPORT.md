# P1 part 3: role-labelled row archives and an independent scorer

Status: built and tested on a sampler-free fake study. No Stim sampling, no sealed data, no study run. Claude wrote
this; it is not an independent audit.

Addresses Codex v11 NEW-5 ("paired scoring and input-role separation") and the archive half of NEW-4.

## What was added

- `evidence.py`: `Rows(draws, roles)` wraps the ledger's `Draws` for one episode. Every partition of the frozen draw
  plan has one role: `detector_only`, `calibration` or `evaluation`. Rows are written into the episode archive under
  role-labelled members:
  - `detector_only/<key>`
  - `calibration_det/<key>`, `calibration_lab/<key>`
  - `evaluation_det/<key>`, `evaluation_lab/<key>`
  - `prediction/<key>/<arm>`
  All arrays are boolean and packed along the last axis.
- Label withholding: `evaluation(key, fn)` returns the detector rows only. The labels stay inside `Rows`.
  `predict(key, arm, pred)` takes a boolean array of exactly one prediction per evaluation row, refuses a second
  prediction for the same arm, and returns only the error count. `finish(arms)` refuses unless every evaluation
  partition has a prediction from every declared arm. Every arm is therefore scored on the same rows in the same order.
- `scorer.py`: a standalone scorer using only the standard library and numpy. It imports no study, lifecycle or
  evidence code. For each committed episode it checks:
  1. The archive members are exactly the set the record's roles and arms imply, with no duplicates and nothing extra.
  2. The record's `draws` equal the ledger's `seeds/<seed>.done` for every key.
  3. Every unpacked partition has the shape and SHA-256 digest the ledger recorded when the sampler returned it.
  4. Packing is canonical, with padding bits zero. This closes a gap the unit test found: unpacking ignores padding
     bits, so altered bytes could pass the digest check.
  5. Each arm's errors are recounted from predictions against labels and compared with the record.
  It runs as `python scorer.py <run> <ledger> <out.json>` and exits 0 only if every check matches.
- `study_p1.check_study`, the admission check, now also requires:
  - that the record's `evidence.roles` equal the frozen plan's roles;
  - that the scorer accepts every episode before the study's own `admit` runs.
  A run whose counts or rows disagree with the ledger cannot be published as succeeded.
- `study_p1.draws(ep, plan)` now returns `evidence.Rows` over the ledger `Draws`. The plan format is
  `{key: (seed, rows, role)}`.

## Tests (23, all pass; 970 s on this machine)

New or changed in this part:
- `test_01`: a successful run also passes the scorer through its command line, and arm A has fewer errors than arm Z.
- `test_13`: the record claims one more error than the archive gives. Admission refuses, citing the independent
  scorer.
- `test_14`: one arm skips one evaluation partition. Rejected inside the job ("arms predicted").
- `test_rows_and_scorer`: covers four cases.
  - Role rules: drawing a key under the wrong role is refused.
  - Label withholding.
  - Bit flips: flipping a data bit or a padding bit in each of four members (detector-only rows, calibration labels,
    evaluation labels, a prediction) is caught.
  - Archive members: an extra archive member is caught.

The earlier parts' tests (launcher 01–08, ledger 09–12, unit tests) still pass with the new plan format.

## Limits

- The separation is an interface, not a sandbox. Code in the job's process could still read the private label arrays.
  The FB3 protocol must state that the job uses only this API, and review must check that it does.
- The scorer trusts the ledger files. The ledger lives in the git common directory, outside the run folder, but
  nothing signs it.
- Calibration labels are returned to the policy by design. The protocol must say which partitions are calibration.
- No mutation testing yet of the checks themselves, such as deleting a check and seeing whether a test fails.
- Not yet done: P1 part 4 (guard wiring and resource measurement) and part 5 (replay evidence: detector counts and
  estimator checks).
- Tested only against the fake study. Not yet connected to a real decoder-bank job.
