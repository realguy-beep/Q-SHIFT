# P1 part 4: the whole-run guard wired into the launcher

Status: built and tested on a sampler-free fake study. No Stim sampling, no sealed data, no study run. Claude wrote
this; it is not an independent audit.

Addresses Codex v11 checklist item 5 ("resources and interruption") / NEW-6. Before this part, the guard on
`claude/qshift-v11-p1-run-limits` existed, but nothing forced a study to use it.

## What was added

- `guard11p1.py`, `tests/test_guard.py` and `tests/run_hotfix.py` are copied **unchanged** from `5f0005e90`
  (`guard11p1.py` sha256 `8007a314…a9f38ba7`, the same bytes as at that commit).
- `guarded.py` binds the guard to a study:
  - **The freeze carries the limits:** `limits` is a new freeze field `{"seconds", "memory", "disk", "free"}`. All
    values are whole positive numbers and are checked by `verify`. A missing, extra or fractional limit is refused.
  - **`launch_p1.py run` is the start.** It verifies the freeze, runs the preflight and resolves the admission entry.
    It refuses if this seed inventory already has a claim or a guard record. Otherwise it runs
    `launch_p1.py launch` as the guard's child, under exactly the frozen limits. The guard record goes to
    `<ledger>/guard/`. That folder is outside the run folder and can be created only once.
  - **`launch` refuses an unguarded start before it claims the attempt**, so a refused start spends nothing. It
    needs all of these:
    - the attempt's guard record exists, is still open, and carries the frozen limits;
    - its parent process is the guard that wrote that record;
    - Windows reports that its immediate job has the frozen memory limit, kill-on-close, and no breakaway allowed.
  - **`admit` also requires `guard11p1.accepted`** on that record: a clean exit, no limit reached, no process left,
    a sane memory reading, and the frozen limits. Its provenance reports the guard's measured figures. The guard is
    checked first, so a run the guard ended is refused before its run folder is even read.
- v11's per-job stall timeout stays in place as a separate guard.

## Tests

- **Launcher suite (28 tests):** 27 passed in the full run (2,545 s). test_18 failed in that run on a wrong
  assertion, explained below. After the fix, test_18 passed on its own (203 s). The full suite was not rerun after
  that one-line test change.
- **Guard's own suite (22 tests, copied):** all pass (90 s). It includes the hotfix lifecycle tests run inside the
  guard's job, and a scan of this package for CRLF and local paths.

New in this part:
- `test_15`: `launch` started directly is refused with "not started by the guard". No run folder and no claim are
  made, and a guarded start afterwards still succeeds.
- `test_16`: a guard started by hand with the frozen limits, but with its record outside the attempt's ledger
  folder, is refused. Nothing is claimed.
- `test_17`: a terminal failure is rehearsed by a job that stalls after its first draw. With a 150 s limit:
  - the guard ends the tree (`time_limit`, no process left);
  - the claim and a spent seed remain;
  - `admit` refuses, citing the guard;
  - a second start is refused with "already launched".
- `test_18`: a job asks for 16 GiB after its first draw, against the 3 GiB cap. The guard ends the run
  (`memory_limit`, no process left) and `admit` refuses.
- `test_19`: missing, fractional or extra limits are refused before any run folder or guard record exists.
- `test_01`: a successful run is admitted with the guard's figures reported.
- All earlier tests now start through the guard.

## Found while testing

**Windows' peak job memory includes a refused request.** In test_18, the guard reported a peak of 18,840,649,728 B
against the 3,221,225,472 B cap. That is the refused 16 GiB plus about 1.55 GiB actually in use. The test had assumed
the peak stays under the cap. That was wrong, and the test now checks the difference instead. Consequence: in the
record of a run the guard ended for memory, `peak_job_memory` is not memory that was in use. `accepted()` already
rejects any peak above the limit, so this cannot make a failed run look clean.

## Measured (fake study only)

These are from test_01: 3 episodes, 2 workers, 54 small draws.

| Figure | Value |
|---|---|
| Peak job memory | 1,646,268,416 B (1.53 GiB) |
| Peak disk (run folder and guard record) | 39,642 B |
| Processes | 18 |
| Wall time inside the guard | 192 s |

Most of the memory and time is the interpreters and the per-process environment checks, not the work. **These are
not the study's figures.** The figures for the real study (FB3) must come from a guarded rehearsal of real episodes.
That rehearsal samples, and so needs its own approval. Codex's arithmetic (`MINIMUM_EVIDENCE_SCHEMA.md`, 84.01 MiB
of raw packed input for a 64-episode study) gives a floor for the disk limit, not a measurement.

## Limits

- **Windows only.** The checks stop accidental or unguarded starts, not forgery. A process that writes the record,
  creates a job with the same limits and starts the launcher would pass.
- **Disk accounting has gaps.** The ledger's seed files are outside the run folder and the guard record, so they are
  not counted towards the disk limit. The disk limit is polled, not a quota.
- **Any guarded start uses up the attempt.** A failure after the guard starts, even before the claim (for example,
  the inner preflight), leaves the guard record, and a new freeze is needed. The outer command runs the same
  preflight first so that this case should not arise.
- **Still open:** P1 part 5 (replay evidence: detector counts and estimator checks), and tests that remove each check
  to show a test catches its absence. Integration with a real decoder-bank job is also still to do.
