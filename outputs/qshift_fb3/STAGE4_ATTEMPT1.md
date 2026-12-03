# FB3 Stage 4, attempt 1: stopped at the memory limit (2026-12-03)

**Claude's own work, not independently reviewed.**

## What happened

- **Launch:** under the owner's approval ("Yes, start Stage 4"), at freeze commit `efacf30` (`FB3_FREEZE.json`), with seed inventory `qshift-fb3:dev` (`FB3_SEEDS.json`, sha256 `b17c381f…`).
- **Progress:** the guarded launch verified the freeze, passed preflight, claimed the inventory and submitted all 72 jobs, then started 6 workers.
- **Stop:** after 74 s the guard stopped the job tree with state `memory_limit`:
  - peak job memory 12,896,354,304 B, over the 12 GiB limit;
  - 55 processes; peak disk 22,765 B.
- **Data:** no seeds were drawn, and no labels or predictions exist. The run's ledger holds no seeds, labels, predictions or broker records. No episode ran, so no result exists and none was seen.
- **Preserved:** the run folder and the ledger (`ATTEMPT.json`, `PLAN.json`, `BOUND.json`, the guard record) are kept, uncommitted. The runner refuses a second launch on this inventory.

## Cause

The guard's limit is a Windows job memory limit, which counts **committed** memory, not physical memory. Measured without sampling:

| Measurement | Result |
|---|---|
| A bare Python process | 8 MB private |
| After `import numpy` | ≈500 MB private, but only ≈29 MB resident. OpenBLAS sizes its buffers for 16 threads. |
| All 50 fixed-key decoders built and cached in one process | +0.17 GiB private |
| One worker's controller tree, run without sampling (`test_controller_runs_in_its_own_process`, before any identification process) | 2.32 GiB private, but only 0.38 GiB resident |

- **Per worker:** ≈2.3–3.3 GiB committed. That covers the worker, the step process and the identification process.
- **At 6 workers:** ≈14–20 GiB committed, while physical use stays small. The machine's commit limit is 39.2 GiB, with 15.2 GiB of RAM.
- Stage 2 did not measure memory. The build notes listed that as open.

## Attempt 2

Every change is parameters or file names. The study code, controller, criteria and checks are unchanged.

- **Workers:** 4, not 6. The expected commit is ≈10–14.5 GiB.
- **Job memory limit:** 20 GiB, not 12 GiB. It is still under the machine's commit limit, and physical use is ≈1 GiB per worker or less.
- **Fresh seeds:** a new namespace `qshift-fb3:dev2`, written to `FB3_SEEDS_A2.json` and `FB3_PARAMS_A2.json`. They are screened against attempt 1's `FB3_SEEDS.json` and `FB3_PARAMS.json` as well as every earlier inventory.
- **Decoder identities:** `FB3_IDENTITY.json` is reused unchanged. It is re-checked against the installed decoders before the new seeds are written.
- **New freeze:** `FB3_FREEZE_A2.json`.
- **Timing:** about 24 h for the run and about 30 h for admission at 4 workers. Both are under the 48 h limit.
