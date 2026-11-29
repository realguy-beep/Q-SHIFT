# P2: runner hardening for Codex's P1 review

Base: P1 `6372177c5` (unchanged). Reviewed by Codex at `b30577d60` (codex/qshift-p1-independent-review; HOLD for real
sampling). New package `outputs/qshift_p2_runner/`. **Claude's own work, not an independent audit.** Tested on a
sampler-free fake study only. No Stim sampling, no sealed data, no study run. DB8 remains VOID under its original
Section 8 (descriptive NO ADVANCE). CF2 remains NOT CONFIRMED. FB2 stands as development evidence only (ruling A).
This is not an experimental GO.

## The design change

P1 let the study's job draw through the ledger, with its own plan and its own callbacks. P2 inverts that: **the runner
drives every episode.** The study supplies only frozen functions:

| Function | What it does |
|---|---|
| `plan` | An ordered list of partitions. It names inventory keys, never seeds. |
| `sampler` | Called only by the broker process. |
| `step(ctx, job, t, state, view)` | The controller. Returns the new state, one key per arm, and the block's trace output. |
| `decode(ctx, key, det)` | One decoder's predictions for the given detector rows. |
| `preflight`, `seed_keys`, `episodes`, `admit` | As in P1. |

For each block t, the runner:
1. draws the block's partitions in the frozen order, through the broker;
2. calls `step` with only what the freeze makes visible at t;
3. decodes each of the block's evaluation partitions with each declared arm's chosen key.

## Codex findings and what P2 does

| Finding | P2 | Test |
|---|---|---|
| P1-01 Critical: job-supplied plans and callbacks could draw before the frozen plan was checked | The runner builds each plan from the frozen `plan` entry and takes every seed from the frozen book. Before the claim, inside the guard, every job's plan must use each book seed exactly once, with valid roles, rows, widths and block order. The broker builds the plan itself, draws only the next planned partition, and checks shape, width and roles before confirming. | test_05 (unknown key, duplicate, missing), test_06 (wrong width: refused, seed stays spent), `test_broker_protocol` (out of order, beyond the plan) |
| P1-02 Critical: labels and error counts reachable by the policy | A separate broker process does all sampling. Evaluation labels never leave it: they go to `<ledger>/labels/<job>.npz` and are absent from every archive. No error count exists during the run; scores are computed only at admission, by `scorer2.py`. | test_01 (no `evaluation_lab` member, no `errors` anywhere in the records), `test_broker_protocol` (evaluation draw returns detector rows only) |
| P1-03 Critical: one attempt per inventory hash only | `<git common dir>/qshift-ledger/spent/<seed>` is created exclusively before every sampler call, whatever inventory the seed came from. A claim is refused if any of its seeds is already spent. | test_07 (a second book sharing one seed: refused before its claim), `test_spend_registry_spans_inventories` |
| P1-04 Major: child outside the job during start-up | `guard_p2.py` creates the child inside the job (`PROC_THREAD_ATTRIBUTE_JOB_LIST`) and passes it only the log and null-input handles. | guard tests: child in the job at its start; guard killed right after creating the child leaves no process |
| P1-05 Major: work outside the guard; ledger not counted | `run` and `admit` read only the committed freeze; all study code (verify, preflight, steps, decoders, admission) runs inside a guard. The ledger's seeds, labels and predictions folders and the spend registry count towards the disk limit. `accepted` now also checks elapsed time and the disk peak. | test_02, test_03 (a failed preflight is inside the guard and spends the attempt, with no draw), guard tests (edited records) |
| P1-07 Major: no decision-time cutoff in replay | `View` holds only partitions with role r and block u ≤ t − lags[r] (frozen lags), and never an evaluation partition. The same rule applies in the run and in the replay. | test_08 (current-block calibration), test_09 (evaluation partition), `test_view_visibility` |
| P1-08 Major: trace completeness | Exactly one trace item per block. Every item has exactly the frozen fields, with types and bounds. Blocks with evaluation partitions must carry exactly one key per declared arm; other blocks carry none. | test_10 (missing arm), test_11 (out of bounds), `test_trace_item_and_spec` |
| P1-09 Major: predictions not bound to key and rows | Decoding is done by the runner with the step's key, so the key-to-prediction link is made by construction. Admission re-decodes every prediction from the archived rows and the recorded key. The broker records each prediction's digest when it is received, so an equal-count change is caught by the standalone scorer. | test_13 (unstable decoder), `test_scorer_catches_equal_count_and_archive_edits` |
| P1-10 Major: guard record not bound to a run | The run binds `{run_id, outcome, close_sha256}` into its guard record. Each admission binds `{run_id, output_sha256}` into its own record (`<ledger>/admit/<n>/`). Admission requires both. | test_01 (a guard record re-bound to another run is refused), test_04 (a killed run has no binding and is not admitted) |
| P1-06 Major: roles and environment | The sampler, controller (`step`), decoder and analyser (`admit`) are now frozen entry roles. Still open: modules are imported before their file hash is checked, and native libraries and startup hooks are trusted. | — |
| P1-11 Major: real study gate | Open. | — |
| P1-12 Minor: check-removal runs for P2 | Not done yet. | — |

## Tests

- **`tests/test_runner.py`:** 19/19 pass (1,352 s). This is 13 integration tests with real processes, a real git
  repository and the real guard, plus 6 unit tests.
- **`tests/test_guard_p2.py`:** 25/25 pass (152 s). These are the 22 P1 guard tests adapted to `guard_p2.py`: clean
  runs now bind, and the suspend-and-resume fault test was replaced. They also include 3 new tests (unbound run
  refused, child in the job from its start, guard death right after creation) and still run the P0 hotfix lifecycle
  tests under the guard.

Measured on the fake study (3 episodes, 2 workers), inside the run guard:

| Peak job memory | Processes | Peak disk | Time |
|---|---|---|---|
| 2.72 GiB | 27 | 57,947 B | 159 s |

The broker adds one interpreter per worker, so the test memory cap was raised from 3 to 6 GiB.

## Limits

- **The broker is a process boundary, not a sandbox.** The worker runs as the same user and could read the broker's
  memory or the ledger's label files through operating-system calls. The protocol never sends it a label.
- **`step` and `decode` run in the same worker process.** The runner holds evaluation detector rows (not labels)
  while decoding, so a step that inspected the runner's frames could reach them.
- **The registry covers one repository on one host.** A clone elsewhere has its own registry. Deleting ledger files
  resets it, and nothing is signed.
- **Replay uses the study's own frozen code.** An independent re-implementation of g, fit, gf1 and AD3 matching is
  still a review task. Exact equality assumes the frozen runtime.
- **One guarded start is one attempt.** This is the policy Codex proposed. A failed preflight therefore needs a new
  freeze, though no seed was drawn.
- **Windows only.** The guard-identity checks stop accidental starts, not imitation.
- **Not yet done:**
  - check-removal runs for P2;
  - the FB3 controller as a `step`;
  - the F03/F04/F05/F07 protocol items;
  - a real resource measurement, which needs sampling approval.
