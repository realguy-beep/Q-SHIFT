# FB3 Stage 1: second-pass review (plan §3.D) and responses

**Who and how:** a Claude reviewer started in a fresh context, without the build conversation, on 2026-12-02. It read the plan, `BUILD_NOTES.md` and the package. It ran only `tests.test_fb3` and read-only checks. It sampled nothing.

**It is not independent.** The same model family wrote the build. This pass only catches mistakes in the builder's reasoning that the reviewer happened not to share.

The report below is condensed. Each finding is followed by the builder's response.

## Verdict

- **No blocker.**
- **Fidelity to FB2, checked by reading:** the controller reproduces FB2's `episode_job` key computation for every FB3 arm. That covers the order, the lags, and blindness to the truth on every key. `decode` is equivalent to FB2's prediction.
- **Analysis:** the criteria are FB2's byte for byte, with F07 added.
- **Main risk:** the real controller had never run through the new step process, and Stage 2 as written would not have run it there either.

## Findings and responses

| # | Severity | Finding | Response |
|---|---|---|---|
| 1 | should-fix | `fidelity_fb3.py` ran the step in process and used its own sampler and reference calls. So Stage 2 would not exercise the step process: its protocol, the bool/uint8 round trip, or the identification process started from it. | **Fixed.**<ul><li>`step_child.py`'s loop is now `serve()`. The run's entry calls it with the frozen resolver and environment checks.</li><li>`fidelity_step.py` calls it with `fb3_study.step` and records the inputs it traces.</li><li>Fidelity episodes run through an `IsolatedStep` started as that process, and use `sampler_from` and `reference_from`.</li><li>New test `test_controller_runs_in_its_own_process`: the real controller runs in its own process over the protocol (numpy rows, blocks 0–6) and returns every arm.</li><li>Still not exercised before Stage 4: the guard, broker and ledger with the real study, which needs a freeze. Stated in `fidelity_fb3.py`.</li></ul> |
| 2 | should-fix | The `reference` entry was untested: `fake_study2` had none. The `reference_overlap` mutant could not be killed. The mutation report and the test results did not exist yet. | **Fixed:** `fake_study2.reference`, `reference_overlap` and `step_a_only`, with new tests `test_17_reference_arm_beside_the_controllers` (run and admission) and `test_18_reference_may_not_overlap_the_controller`. The mutant now targets them. Test and mutation results are recorded in `BUILD_NOTES.md` and `outputs/qshift_fb3_mutation_v1/`. |
| 3 | should-fix | `prepare_fb3.py` did not screen `outputs/qshift_bposd_target80_v1/DEV_SEEDS.json`, committed after FB2. It also read only `seeds`. | **Fixed:** that file is screened, and every seed field of each extra file is read. The other committed inventories outside the chain list no seed values: they hold generation rules, the same scope FB2's chain had. Tested. |
| 4 | should-fix | The step process ran its origin check only at `init`, so modules the controller imports on first use were never origin-checked. `_full_replay` workers never checked either. | **Fixed:**<ul><li>The step process re-runs the check on a new `close` operation, which `IsolatedStep.close` requires.</li><li>Replay workers check before and after.</li><li>New test `test_19_module_imported_mid_episode_is_origin_checked`: a step that imports an unfrozen module mid-episode fails the run.</li><li>New mutant `step_close_skips_origin_check`.</li></ul> |
| 5 | note | The time estimates were low. The run's close would replay 72 controllers in sequence (+≈10 h). Decoding once per arm, not once per distinct key, adds ≈13%. The run is then ≈23 h and admission ≈20 h. Memory was never measured. | **Partly fixed:** the run's close now replays in parallel (`full_replays(..., decode=False)`), so it adds ≈10 h / 6 ≈ 2 h. Revised: ≈16 h run and ≈20 h admission, both under the 48 h limit. Peak memory is to be measured in Stage 2. Recorded in `BUILD_NOTES.md`. |
| 6 | note | `decide` still filled "alternatives_that_may_be_proposed" after the line stopped. | **Fixed:** renamed `other_arms_passing_reported_only`. With F07 the line stops regardless. |
| 7 | should-fix (test) | The ORACLE edit in `test_reconstruction_catches_edits` was always skipped, because block 7 is always A. | **Fixed:** the edit value is now `bank:ZZ`, and the test asserts that all four edits were applied. |
| 8 | note (test) | Some checks are weak:<ul><li>`test_controller_never_reads_the_truth` is a source scan only;</li><li>the U_OUT5 exclusion of ADAPT3's 400 is not tested;</li><li>the IDK re-alarm is tested only on the reconstruction.</li></ul> | Accepted as limits:<ul><li>The truth check is backed by the step process, which is never sent the truth, and by Stage 2 fidelity.</li><li>The U_OUT5 exclusion is in the `select_fb3.py` code and is now listed as an untested limit.</li></ul> |
| 9 | note | `compare` does not compare `seg0`, `g_prev` or the `src_*` fields. | Accepted: every decoded key, error count and bit is compared, and the arm coverage is asserted. Those fields are recorded but decide nothing. |
| 10 | note | Replay at admission, checked by reading: no path skips re-decoding. The `full_replay_missing_episodes` mutant will survive. | Agreed: it is an equivalent mutant. |
| 11 | note | The step process is process separation, not a sandbox. It could read files on disk. | Agreed and declared: the FB3 controller reads none of them. |

## Suspected, not verified (left for Stage 2)

- ~~`model_of` sorts an estimate key's support. Is the BP+OSD result the same as with FB2's order?~~ **Resolved by the builder, without sampling:**
  - The sorting is done by `ad2.model_key` (FB2's own code), and the burst is one `CORRELATED_ERROR` over the support.
  - Reversing the support gives a byte-identical DEM, now tested in `test_support_order_does_not_change_the_dem`.
  - FB2's estimate model is itself `brt.zspec(p_hat, b_hat)` (`ad1.estimate_window`), which `model_of` rebuilds from the key's exact floats.
- Does any native library write to the step process's stdout? The new test shows the real controller does not, up to the first scored block.
- Memory headroom under the 12 GiB job limit.
