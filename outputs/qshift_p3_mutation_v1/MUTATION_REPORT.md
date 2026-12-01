# P3 runner: check-removal (mutation) run

**Claude's own check, not independent.** P3 is Claude's work, and so is this run. It is preparation for the Codex review requested in `outputs/qshift_p3_review_request_v1/CODEX_P3_REVIEW_REQUEST.md`, not a replacement for it. It does not close any finding and authorizes nothing.

- **Package tested:** `outputs/qshift_p3_runner/`, at reviewed commit `cd07d2dd4`. It was not edited: every mutant was applied to a temporary copy.
- **Method:** the same as the P1 run (`outputs/qshift_p1_launcher/tests/mutation.py`) and Codex's P2 run. Each mutant removes or weakens one check. The tests named for it then run, and the mutant is *killed* if they fail and *survives* if they pass.
- **Boundaries:**
  - No Stim sampling: the tests use P3's fake study with numpy draws.
  - No sealed data was read.
  - No study was run.

## Files

| File | What it is |
|---|---|
| `mutation_p3.py` | The harness and the 30 mutants |
| `MUTATION_RESULTS.json` | Run 1: every mutant against the P3 tests selected for it |
| `tests/test_p3_survivors.py` | 8 new tests, written to kill the run-1 survivors |
| `MUTATION_RESULTS_NEW.json` | Run 2: each survivor against its new test (`--new`) |
| `MUTATION_RESULTS_FULL.json` | Run 3: the two remaining survivors against all 25 tests in `test_runner` (`--full`) |

Reproduce from this folder:

```
python -B mutation_p3.py MUTATION_RESULTS.json --baseline
python -B mutation_p3.py MUTATION_RESULTS_NEW.json --baseline --new
python -B mutation_p3.py MUTATION_RESULTS_FULL.json --full worker_plan_digest broker_manifest_plan
```

The repository is public, so test output in the result files has local absolute paths replaced by `<home>` and each line cut to 600 characters. All three runs started before the harness did this itself, so their files were redacted afterwards with `python -B mutation_p3.py --scrub <file>`, which changes only the `tail` text.

Run the new tests against the unchanged P3 from the repository root:

```
python -B -m unittest discover -s outputs/qshift_p3_mutation_v1/tests -p "test_*.py" -v
```

## Results

**Baselines.** Both baselines passed on unchanged copies: run 1's 16 selected P3 tests in 1,798 s, and run 2's 8 new tests in 14 s. The 8 new tests also pass when run directly against the repository's P3.

**Run 1, P3's own tests:**
- 18 of 30 mutants were killed and 12 survived.
- Every killed mutant failed for its intended reason. The tails are in the JSON.

**Run 2, new tests:** all 10 survivors that were targeted were killed. Two survivors were left untargeted (see below).

| Finding | Mutants | Run 1 killed | Survivors | Killed by new tests |
|---|---:|---:|---|---|
| B1: bound plan, one broker | 12 | 4 | 8 | 6 of 8 |
| B2: what a step sees | 6 | 5 | `view_not_a_copy` | yes |
| B3: pristine rows | 2 | 1 | `prediction_not_copied` | yes (equivalent today, see below) |
| P1-02: no scoring in the run | 1 | 0 | `run_admission_scores` | yes (static test) |
| P1-03: P1 intents screened | 1 | 1 | — | — |
| P1-05: guard before study code | 3 | 3 | — | — |
| P1-06: entry hash before import | 1 | 0 | `entry_hash_after_import` | yes |
| P1-09: scorer manifest | 3 | 3 | — | — |
| P1-10: BIND.json | 1 | 1 | — | — |
| **Total** | **30** | **18** | **12** | **10 of 12** |

## What each survivor meant

Each row says what was missing from P3's tests, and how the new test closes it.

- **`view_not_a_copy` (B2).**
  - *Gap:* `_ro` used `np.asarray` in place of a copy, so the view held the runner's stored array. It was still read-only, but a step can set `writeable = True` on an array that owns its data and then edit the store.
  - *New test:* the view's arrays must not share memory with the store, and an edit made through the view must not reach it.
- **`prediction_not_copied` (B3): equivalent in today's pipeline.**
  - *Why equivalent:* both emitters, `Client.predict` in the run and `packbits` in the replay, serialize the array at once. So a decoder that later edits an array it returned changes nothing.
  - *New test:* pins `run_steps`' own contract with an emitter that keeps the array. It guards against a future emitter that does not serialize.
- **`entry_hash_after_import` (P1-06).**
  - *Gap:* P3 had no attack test for this. With the hash check moved after the import, an unfrozen module's top-level code ran before the refusal.
  - *New test:* the unfrozen module is refused and its code never runs.
- **`run_admission_scores` (P1-02).**
  - *Gap:* the run happens inside the guard's subprocess, so no behavioural test can watch it.
  - *New test:* a source-level (AST) check. The run's `admission=` call passes `check_evidence` its four arguments and no `score`. This is weaker than a behavioural test.
- **`brokers_equal_jobs` (B1).**
  - *Gap:* nothing tested an extra broker start in the ledger.
  - *New test:* `L.check` refuses a broker started for a job outside the plan.
- **`evidence_bound_plan` (B1).**
  - *Gap:* `PLAN.json` and `ATTEMPT.json` can be consistent with each other but not with the frozen plan function. With the check off, admission still refused, but later and for another reason ("missing or unexpected sampler calls").
  - *New test:* pins the specific refusal.
- **`record_plan_digest` (B1): the only layer for its field.**
  - *Gap:* with the check off, the independent scorer accepted a record whose broker manifest named another plan digest. The fixture then stopped at replay, which does not compare manifests either.
  - *New test:* a tampered manifest is refused with this reason.
- **`broker_run_holds_attempt`, `broker_guard_open`, `broker_in_guard_job` (B1).**
  - *Gap:* the broker's entry checks were never exercised. With `broker_in_guard_job` off, a broker process outside the guard's job **started the episode without error**. The other two were each caught by the next check down, with another message.
  - *New test:* one test starts real broker processes and checks each refusal by reason. It also checks that no broker start is recorded.

## Remaining survivors (not targeted)

- **`worker_plan_digest`:** the worker's check that the bound plan equals the run's digest.
- **`broker_manifest_plan`:** the worker's check that the broker drew from the run's plan.

These are early-fail layers inside the worker process. Testing them alone would need a full guarded run with `PLAN.json` and `ATTEMPT.json` swapped consistently mid-run. Reading the code, admission would still refuse such a run through `evidence_bound_plan` (now pinned) and the replay.

Run 3 ran both against all 25 tests in `test_runner`. Result: **both survived**. All 25 tests passed for each, in 1,875 s. No P3 test depends on either check alone, so they stay as untested backup layers. A test for them would need to swap the plan files during a guarded run. That is left to the reviewer or to the FB3 runner.

## Limits of this check

- It is Claude's check of Claude's code. Codex's independent review is still needed; a separate author picks different mutants and different attacks.
- **Mutants are check removals and moves only.** Logic errors that pass every check, such as a wrong lag in `_lags` or a wrong seed in the plan, are not mutants here.
- **Some kills rest on the refusal message.** Where another layer would also refuse, the new test pins which layer refuses. This shows the check is exercised, not that it is the only defence.
- **`run_admission_scores` is killed only by a static test.**
- **Not touched:** P3's declared limits (`sys._getframe` reach, no sandbox, unanchored tamper evidence, single-host ledger).
- None of the P1/P2 findings is marked CLOSED here; that is for the reviewer.
