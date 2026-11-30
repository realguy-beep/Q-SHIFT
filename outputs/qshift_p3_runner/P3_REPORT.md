# P3: runner corrections for Codex's P2 review

Base: P2 `f82131cbc` (unchanged). Reviewed by Codex at `5b0bd1e88` (codex/qshift-p2-independent-review; HOLD for real
sampling). New package `outputs/qshift_p3_runner/`, a corrected copy of P2. The module names are kept, so the diff
against `outputs/qshift_p2_runner/` shows each change. **Claude's own work, not an independent audit.** Tested on a
sampler-free fake study only. No Stim sampling, no sealed data, no study run. DB8 remains VOID under its original
Section 8 (descriptive NO ADVANCE). CF2 remains NOT CONFIRMED. FB2 stands as development evidence only (ruling A).
This is not an experimental GO.

## Codex's three blockers

| Blocker (Codex P2 review) | Cause in P2 | P3 | Test |
|---|---|---|---|
| A broker spent a seed against a different partition than the supervisor approved | The broker called the study's `plan` again in its own process | The plans checked inside the guard are written to the ledger as `PLAN.json`, with their digest in `ATTEMPT.json`. The worker and the broker draw only from that plan and never call `plan` again. The broker receives only the run id and job name; it derives its context from the committed freeze. It checks that the run holds the attempt, that it runs inside the open run guard's job with the frozen limits, and that it is the episode's first broker (`brokers/<job>`). `plan` must also be deterministic (it is called twice, and the results must be equal). | test_14 (a plan that assigns seeds differently in a broker process: every spent seed matches the bound plan), test_05 (`plan_flaky`), `test_bound_plan_and_one_broker_per_episode` |
| A controller read current-block calibration despite the lag | `View` kept the whole store in `view._s` | Each step gets a fresh `View` holding read-only copies of only the partitions visible at t. A block's evaluation partitions are drawn only after its step has returned, and the plan must list them last in each block. | `test_step_sees_nothing_outside_its_lags` (a step that hashes everything reachable from its view; changing any hidden partition leaves decisions 0..t equal), test_05 (`plan_eval_first`), test_08, test_09, `test_view_visibility` |
| One decoder changed the evaluation rows seen by the next arm | Every arm's decoder got the same array | Every decoder call gets its own copy of the rows, and predictions are copied out. This holds in the run and in the replay. | test_15 (a decoder that flips its input in place: every archived prediction equals the archived rows' first column), `test_each_decoder_call_gets_pristine_rows` |

## Codex's other findings

| Finding | P3 | Test |
|---|---|---|
| P1-02 provisional scoring before the terminal close | The run's admission checks evidence only: the ledger, the archive, the manifest, and the step and decoder replays. It reads no evaluation label, counts no error and runs no study `admit`. Scores and the study's analysis exist only in the `admit` command, after the close. | test_01 |
| P1-02 / P1-09 / P1-10 provenance before scoring | The broker's manifest goes into each committed episode record, so the closing hash covers it. It holds the digests of the bound plan, the label file, the prediction-digest file and the job's registry, intent and done records. The scorer checks it; coordinated edits of a ledger file are caught. | `test_scorer_catches_equal_count_and_archive_edits` (label file, prediction-digest file, done record) |
| P1-03 P1 spends not screened | A claim is refused for any seed with an intent in any inventory folder of the repository's ledger, including the P1 launcher's, which wrote no registry entries. | `test_claim_screens_p1_intents`, test_07 |
| P1-05 inner commands ran plan code before refusing | `launch` and `admit-inner` check the guard identity from the committed freeze, read through git, before any study module is imported or called. | test_02 (a plan that leaves a mark when called: no mark after either refusal) |
| P1-05 output outside the counted folders | The child's TEMP and TMP are inside its guard record, which counts towards the disk limit. Admission writes its output inside its own record; the outer command copies it to the requested path only after the guarded admission is accepted. The broker records count too. | test_01 (TEMP folder and admission output inside the records) |
| P1-06 a module could run before its origin check | An entry module's file is located and its hash checked before it is imported. Entry modules must be top-level. | (fixture entries; no new attack test) |
| P1-10 BIND.json disagreement accepted | `accepted` requires `BIND.json` to exist and equal the record's `bound`. | test_01 (edited `BIND.json`: admission refused) |

## Tests

- **`tests/test_runner.py`:** 25 tests: 15 integration tests with real processes, a real git repository and
  the real guard, plus 10 unit tests. On the full run (2,413 s), 24 passed and test_01 failed. Its old check
  edited only `GUARD.json`, so P3's new `BIND.json` check refused first. The test now edits both files together, so
  it still exercises the cross-run check, and it keeps a separate `BIND.json` edit. On rerun, test_01 and
  test_source passed (196 s). The full suite was not rerun after that change.
- **`tests/test_guard_p2.py`:** 25/25 pass (124 s), unchanged from P2.

Measured on the fake study (3 episodes, 2 workers), inside the run guard:

| Peak job memory | Processes | Peak disk | Time |
|---|---|---|---|
| 2,723,450,880 B (2.54 GiB) | 45 | 59,316 B | 119 s |

There are more processes than in P2 (27), because each broker now reads the committed freeze through git itself.
**Correction to the P2 report:** P2's peak of 2,723,299,328 B was 2.54 GiB, not 2.72 GiB (that was the figure in
decimal gigabytes). Codex's 2.53 GiB agrees.

## Limits

- **Trusted study code.** The step, the decoders and the runner share one Python process. The view holds nothing
  hidden, but a step can still reach the runner's own variables (for example through `sys._getframe`), which hold
  the current block's calibration rows. This is a declared trusted-code limit, not a closed boundary. Closing it
  needs the step in its own process, fed only the visible partitions; that is proposed for the FB3 runner.
- **Process separation is not a sandbox.** The worker runs as the same user. It could read the broker's memory, the
  ledger's label files from earlier episodes, or any file the user can read.
- **Disk accounting.** Writes outside the run folder, the guard records and the ledger folders are still not
  counted; the guard is not a file-system sandbox. TEMP is redirected, not enforced.
- **Not anchored.** The manifest, the closing hash and the guard records are files the same user can edit
  together. Tamper evidence against such edits needs a digest kept elsewhere, for example committed or sent to the
  owner after the run.
- **Ledger scope.** The registry and the P1 screen cover one repository's ledger on one host. Deleting ledger files
  resets them, and nothing is signed.
- **Replay uses the study's own frozen code.** It checks determinism and visibility, not the science; an
  independent reconstruction of the FB3 decisions is still needed.
- **One guarded start is one attempt.** A failed preflight needs a new freeze, though no seed was drawn.
- **Cost.** Each step copies every visible partition, which grows with the number of blocks.
- **Not yet done:**
  - a mutation run for P3;
  - P1-08's FB3-specific trace checks and P1-11's study gate;
  - the FB3 controller as a `step`, and the F03/F04/F05/F07 protocol items;
  - a real resource measurement, which needs sampling approval.
