# P1 summary: the runner against Codex's v11 checklist

Branch `claude/qshift-p1-launcher`, local, not pushed. Claude's own work, not an independent audit. Everything was
tested on a sampler-free fake study only. No Stim sampling, no sealed data, no study run. DB8 remains VOID under its
original Section 8 (descriptive NO ADVANCE). CF2 remains NOT CONFIRMED. FB2 stands as development evidence only
(ruling A). This is not an experimental GO.

## Commits

| Commit | Part | Report |
|---|---|---|
| c2f434043 | 1: fixed launcher, preflight, environment and origin checks | P1_LAUNCHER_REPORT.md |
| 818509a4e | 2: attempt and sampler-call ledger outside the run folder | P1_LEDGER_REPORT.md |
| d4cbc65d9 | 3: role-labelled row archives, independent scorer | P1_ROWS_REPORT.md |
| 2c0e51b22 | 4: whole-run guard wired in | P1_GUARD_REPORT.md |
| 4f21a36f0 | 5: ordered counts, decision trace, bounds, replay | P1_REPLAY_REPORT.md |
| fa2d9b51a | check-removal runs, five tests tightened | P1_MUTATION_REPORT.md |

## Tests

| Suite | Result | Notes |
|---|---|---|
| Launcher (`tests/test_launcher.py`) | 34/34 pass (2,874 s) | Full run at 4f21a36f0. A guard-imitation unit test and tighter assertions came later: the unit tests then passed 10/10. The full suite was not rerun after that test-only change. |
| Guard (`tests/test_guard.py`, from 5f0005e90) | 22/22 pass | |
| Check removal (`tests/mutation.py`) | 29 checks: 24 caught on the first pass | The other 5 were caught after the test fixes. |

## Checklist (`REAL_RUNNER_INTEGRATION_CHECKLIST.md`) as it now stands

- **2. Canonical execution path.**
  - **Built:** the freeze names fixed entry points; no callables are accepted; the interpreter runs with `-B -E -s`;
    import roots are declared; stale bytecode is refused; module origins are checked against frozen hashes and
    distribution RECORDs; checks run before the first draw and before every commit.
  - **Open:** a clean single-user snapshot is assumed, not checked beyond `git status`.
- **3. Decoder and information contracts.**
  - **Built:** preflight of every fixed key; a declared learned-key rule (`stop_run`); role-separated partitions; no
    evaluation labels returned to the job; a replay that cannot read evaluation partitions.
  - **Open:** pinned circuit and DEM identities per arm, and the FB3 controller written as a replayable step.
- **4. Sampling provenance.**
  - **Built:** one attempt per seed inventory, across folders and worktrees; durable intent before every call; shape
    and digest checks; a spent seed is never retried; admission checks the ledger against the frozen plan.
  - **Open:** the ledger is unsigned and per host.
- **5. Resources and interruption.**
  - **Built:** the guard is the only start; the limits are frozen; the tree is ended by the OS; time-limit and
    memory-limit failures are rehearsed after a first draw; admission needs the guard's clean record.
  - **Open:** real resource measurements, which need sampling approval; disk use in the ledger is not counted.
- **Evidence schema A and B.**
  - **Built:** bounds and finite values; ordered counts; an exact replay of the decision trace.
  - **Open:** an independent re-implementation of g, fit, gf1 and AD3 matching (review work).
- **Evidence schema C.**
  - **Built:** packed detector-only, calibration and evaluation partitions in separate members; per-arm predictions;
    an independent scorer.
  - **Open:** the separation is an interface, not a sandbox.
- **1. Lifecycle** and **6. study-specific verification:** unchanged from the P0 hotfix, and FB3 is not written.

## What FB3 needs before a freeze (ruling A)

- **The controller:** FB2's controller rewritten as one replayable step over `Rows`/`Inputs`, with its decision
  names and bounds. Fidelity to FB2 then has to be shown by reproducing FB2's records. The loop can no longer be shown
  unchanged line for line.
- **The protocol fixes:** F07 (a failure of B4 alone stops the line), F03 (fidelity for every arm that is used),
  F04 (AD3 and the fixed keys as comparators), F05 (inference limits), and fresh seeds.
- **Approvals:** Codex's verification of P1 and its concurrence on ruling A, then the owner's approval of the FB3
  freeze before any sampling.
