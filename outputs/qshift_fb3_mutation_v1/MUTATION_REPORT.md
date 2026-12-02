# FB3 runner: mutation run

**Claude's own check, not independent.** This is P3's mutation harness (`outputs/qshift_p3_mutation_v1/`), run on FB3's runner (`outputs/qshift_fb3/`) on 2026-12-02. It uses no Stim sampling and no sealed data.

## What it does

Each mutant switches off or alters one check in a copy of the package. The tests selected for that check are then run on the copy.

- **Killed:** a selected test fails.
- **Survived:** every selected test passes, so the check is untested or cannot be reached.

**The mutants (43):**
- P3's 30, unchanged;
- 13 for FB3's new checks:
  - the step process: in process or not, lag, visible set, labels, copied view, and the origin check at close;
  - the reference arms;
  - the run-close and admission replays.

**Baseline:** the 33 selected tests pass on the unchanged copy (3,334 s).

## Result

| Run | Mutants | Killed | Survived |
|---|---|---|---|
| First run (`MUTATION_RESULTS.json`) | 43 | 38 | `step_child_labels`, `fed_too_many`, `fed_too_few`, `replay_prediction_set`, `full_replay_missing_episodes` |
| Re-run of the 2 killable survivors after new tests (`MUTATION_RESULTS_RERUN.json`) | 2 | 2 | none |
| **Final** | **43** | **40** | **3, all equivalent (below)** |

**All 30 of P3's mutants are killed.** On P3 itself, 18 were killed, with 8 survivor tests killing 10 more. The 2 that P3 left untested are now killed by two new tests in `tests/test_survivors.py`.

## The five survivors

| Mutant | Verdict | Why |
|---|---|---|
| `step_child_labels` | **Killed after a new test** | No test sent labels to the step process wrongly. The new test is `UnitTests.test_step_process_sends_labels_only_for_calibration`. It sends a detector-only partition with labels, then a calibration partition without them, and checks that the step process refuses each. |
| `replay_prediction_set` | **Killed after a new test** | No test archived an extra prediction. `test_replay_modes` now adds one, and the replay must refuse it both with and without decoding. |
| `fed_too_many`, `fed_too_few` | Equivalent | The run-close replay feeds back the archived predictions. `archived_predictions` and `run_steps` walk the same order: blocks sorted, the plan's evaluation partitions, then the frozen arms. A missing archived prediction is refused earlier, as "is not archived". `check_item` refuses a step whose actions do not cover the arms. So the decoder is called exactly as often as predictions are fed. These two checks are defence in depth. |
| `full_replay_missing_episodes` | Equivalent | `ProcessPoolExecutor.map` either returns every episode in order or raises. The second-pass review predicted this (finding 10). |

## Limits

- The harness checks that the selected tests notice each change. It does not show that the checks are complete.
- Most tests use the fake study. The real FB3 controller is tested in its own process only up to its first scored block (`test_controller_runs_in_its_own_process`). Stage 2 fidelity is the first full run of it.
