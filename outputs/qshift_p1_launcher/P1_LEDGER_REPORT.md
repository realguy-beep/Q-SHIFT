# P1, part 2: attempt and sampler-call ledger outside the run folder

Answers the v11 checklist's "seed screening and sampler-call provenance" items and Codex's FB2 review F01 ("prevent restart through directory moves"). **Claude's own work, not an audit.** No Stim sampling, no study data. This is not a GO.

## What it does (`ledger.py`, wired into `study_p1.py`)
- **Where it lives:** `<git common dir>/qshift-ledger/<seed inventory sha256>/`. Every worktree of the repository shares that folder, and git neither tracks nor pushes it.
- **One attempt per seed inventory.**
  - The launcher creates `ATTEMPT.json` exclusively, and fsyncs it, before the run folder is reserved.
  - A second launch on the same inventory is refused, whether it targets a new folder, the old folder moved aside, or another worktree. A further attempt needs a new freeze with fresh seeds.
  - `BOUND.json` then names the run that holds the attempt.
- **Every sampler call is journalled before it is made.**
  - The study's frozen `plan` entry fixes each job's `{key: (seed, rows)}`.
  - `Draws.draw` creates `seeds/<seed>.intent` exclusively, and fsyncs it, before calling the sampler. A seed with an intent can never be drawn again.
  - After the call, it checks every returned array's row count and writes `seeds/<seed>.done` with shapes, dtypes and SHA-256 digests.
  - An intent without a done marks a call that may have sampled: the seed is spent.
- **Admission checks the ledger.** Every planned seed must have exactly its intent and done for this run and job, nothing else may have been drawn, and each record's seeds and draw digests must equal the ledger's.

## Tests (20 in `tests/test_launcher.py`, all pass, 690 s)
Part 1's 15 tests, plus:
- **The F01 case:** after a successful run, a second launch is refused both into a new folder (with the first one moved aside) and from a second worktree. No run folder is created.
- **A seed drawn twice:** the run fails.
- **A wrong row count:** the run fails, and the seed stays spent (an intent with no done).
- **An unplanned key:** refused before any intent is written.
- **Admission after success fails** when a done file is removed, and when an extra intent appears.
- **Unit tests:**
  - a second claim or bind is refused;
  - a different run id is refused;
  - an incomplete plan, an extra planned call, a seed already drawn by another job, and seeds repeated within a plan are all refused.

## Limits
- **One host.** A fresh clone elsewhere has its own ledger, and anyone who can delete the ledger folder can reset it. Nothing is signed.
- **What the digests cover:** the arrays the job received, not what it did with them.
- **No rows are archived yet.** That is part 3, row archives with an independent scorer.
- **The study must draw through `Draws`.** An adapter that sends every Stim call through it is part of the real study's build.
- **Not done:** deliberate faults injected into the checks themselves.
