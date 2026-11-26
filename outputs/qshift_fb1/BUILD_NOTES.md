# FB1 build notes

Built under the owner's "Build FB1". **No FB1 seed has been used; nothing was sampled for the study.** The fidelity gate re-ran two DB6 development episodes on their DB6 seeds, as the protocol says. One author (Claude); no independent review.

## What was built
- `fb1_run.py`: the episode loop is DB8's `episode_job` plus 17 lines marked `# FB1`. The test strips those lines and requires the rest to equal DB8's source exactly.
- `fb1_core.py`: the four ID arms as pure state machines, the identification windows and the client for the identification process.
- `ident_child.py`: a separate process that runs ADAPT2's carry and naming and ADAPT3's R1 acceptance, imported unchanged.
  - **Why separate:** ADAPT/IDENT1 code disables the Stim sampler at import, and the episode process must sample. The lock is never lifted; the episode process never imports ADAPT code (tested).
  - **One generalisation:** the carry takes the pre-change state as a parameter (ADAPT2 fixed it to A). It equals ADAPT2's for A (tested).
  - **Restriction:** the rule is built only at the carried background value(s) actually needed. Its result equals ADAPT2's `Rule` at that value (tested).
  - **Thresholds:** τ is read from ADAPT3's committed `TABLE.json`: 2,384.5 for one block, 2,427.7 for two.
- `select_fb1.py` → `SELECTION_FB1.json`: the 502 named classes, the panels and the names of the bank, E and X09 classes. **Every class and every selected truth builds both decoders; no class was skipped** (DB8 attempt 2 stopped on one that did not). 50 of the 502 classes have both observable flips.
- `prepare_fb1.py` → `FB1_SEEDS.json`: 6,552 seeds, screened against 36 inventories including DB8's, all below 2³¹. ADAPT2/3's seeds are at least 2³², so they cannot coincide.
- `fb1_analyze.py`: criteria B1-B4, the decision rule and the reported tables, loading through `runkit.load_strict`.

## Tests (26 pass)
- **Configuration and selection:** the configuration, the selection reproduces, and the support and truth extensions (outside supports return no class).
- **Loop identity:** FB1's loop equals DB8's apart from the marked lines.
- **Run wiring:** the run checks the frozen commit, the runtime, the frozen files and fidelity before reserving the folder.
- **ID arms:**
  - the arm truth table (accept, "none", the three fallbacks, waiting for two blocks, a second alarm);
  - the windows: the carry ends before block a − 1, and L blocks are a − 1 … a − 2 + L;
  - a class whose decoder does not build is treated as "none".
- **Identification process:**
  - it matches ADAPT2 and ADAPT3's frozen code (carry, rule and τ);
  - FB1's sampling circuit is identical to ADAPT2's;
  - exact-model statistics of three U_IN classes are named and accepted.
- **Analysis** on hand-built rows: each criterion fails when it should, plus the sign test and the decision rule.
- **Sampler-free synthetic run:**
  - evaluation rows and truth metadata change no ID decision;
  - **changing block t's detector rows never changes the ID key for block t** (stricter than DB8, whose lookahead uses block t);
  - ID equals W0F before the first alarm.
- **Hygiene:** seeds are exact and disjoint, no seal, LF only, no local paths.

## Fidelity (`FIDELITY.json`, all pass)
- DB6 dev BB_e0 and U_e0 on DB6 seeds. Every DB6 field and every DB6 arm's archive bits are equal. The reference archives are local, bound to DB6's committed records by SHA-256.
- In U_e0 (unknown burst E, onset 8), ID named E's class from block 8's rows and accepted it. Over blocks 9-11 ID made 0, 2 and 0 errors, as ORACLE did; W0F made 5, 9 and 3. This is one fidelity episode, not evidence.

## Timing (`TIMING.json`)
- The two fidelity episodes took 2,340 s and 3,445 s, run in parallel. Decoding was 95% of the time, the identification process about 1% (included in "control").
- **72 episodes ≈ 58 CPU-hours: about 7.3 h with 8 workers, or 9.7 h with 6.** The protocol estimated 8.4 h. Memory per worker was not measured; the run-limits guard would cap it.

## Not done (needs the owner)
- **The run.** Per the protocol, it needs either Codex's review of v11's lifecycle or the owner's waiver. The run-limits guard (v11 P1) is on a local branch not merged here.
- The episode count (72 or 54) and the worker count.
