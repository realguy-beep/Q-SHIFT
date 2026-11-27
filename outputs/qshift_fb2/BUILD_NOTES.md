# FB2 build notes

FB2 was built under the owner's advance authorisation ("draft and run the next build without asking for any permission"). **No FB2 seed was used before the freeze.** The fidelity gate re-ran two DB6 development episodes on DB6 seeds and one FB1 development episode (RX_e1) on FB1 seeds. One author (Claude), with no independent review.

## What changed from FB1
FB2 is FB1's package, renamed. These are the only changes:
- **`fb2_core.IdArm`** has two new options:
  - `expire` (blocks) and `no_off`. Outside them the arm uses W0F's key, with source `keep`.
  - With the defaults the arm is FB1's (FB1's arm tests are unchanged and pass).
  - `last` is updated after the restriction. Only the `hold` fallback reads it, and no FB2 arm uses that fallback.
- **`fb2_config`:**
  - Arms: ID (FB1's), IDK3 (primary: expire 3, no OFF), IDK2 and IDK (no OFF, no expiry).
  - Seed keys are `fb2:`. `block_key(..., ns="fb1")` is used only for the FB1 fidelity episode.
  - The name `FB1_STATES` is kept, so the loop's 17 marked lines are FB1's byte for byte.
- **`select_fb2`:** FB1's 16/12/12 panel classes are removed, then the panels are drawn by the `fb2:` hash. The class list (502) is identical to FB1's (tested), and no class was skipped.
- **`prepare_fb2`:** 6,552 seeds in namespace `qshift-fb2:dev`, screened against 37 inventories including FB1's. None coincides with FB1's (tested), and all are below 2³¹.
- **`fb2_run`:**
  - mode `fb2` for the run;
  - mode `fb1ref` (in-bank only) for the fidelity episode;
  - `replay()` and `compare_fb1()`;
  - FB1's seeds, selection, RX_e1 record, results and post hoc file are frozen as inputs.
- **`fb2_analyze`:** FB1's analysis with primary IDK3 (from the configuration).

## Tests
All of FB1's tests are carried over and adapted, plus:
- **IDK truth table:** expiry, OFF never adopted, OFF then a class, a re-alarm restarting the window, and a fallback.
- **FB1 replay:** driven by FB1's 72 committed records (W0F keys, alarms and the logged decisions), the arms reproduce FB1's ID keys exactly. The IDK arms give `replay()`'s keys, and the replay's errors equal `POSTHOC_FB1.json` for H = 3, 2 and ∞.
- The selection excludes FB1's panel classes and keeps FB1's class list.
- The seeds are disjoint from FB1's.

## Fidelity and timing
See `FIDELITY.json` and `TIMING.json`. The gate took three attempts:
1. **First attempt:** stopped when the session ended, before any record was written.
2. **Second attempt:**
   - All three episodes ran.
   - Then `compare_fb1` crashed: it read a decoder key for `A_nominal`, which has errors but no key.
   - Checked by hand, those records already matched FB1's RX_e1 on every point. That covers all 24 common arms' keys, errors and archive bits, the identification log, and each IDK arm against the replay.
   - The fix compares keys with `.get`. The records are kept in `work/fidelity_attempt1`.
3. **Third attempt:** the gate of record, run on the fixed code. All three episodes pass (`all_pass: true`). On RX_e1 every arm in FB1's record matched, and IDK3, IDK2 and IDK equal the replay.

The gate ran three episodes at once, so its per-episode times (mean 5,197 s) are slower than FB1's gate, which ran two at once. FB1's 72-episode run took 12.5 h with 6 workers, and FB2's should take about the same.
