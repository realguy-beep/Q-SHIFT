# FB3 build plan (draft for the owner's approval)

**Status: draft. Nothing here is approved, built or run.** This is Claude's own plan. Codex's review of P3 was waived by the owner (`OWNER_REVIEW_WAIVER.md`), so nothing here is independently reviewed.

- **Development study, not confirmatory.** No experimental GO.
- **Standing rulings:**
  - DB8 remains VOID under its original Section 8; its retained descriptive numerical result remains NO ADVANCE.
  - CF2 remains NOT CONFIRMED.
  - FB2 stands as development evidence only.
- **Closed:** HELD, and every seal, HIDDEN_COMMITMENT file and `R6_*` record.

## 1. What FB3 is

FB3 is the fresh, prospective replication of FB2's primary rule that ruling A requires. Ruling A is in `outputs/qshift_fb2_deviation/DEVIATION_RULING_PROPOSED.md` (owner, 2026-11-29). FB3 runs on the new runner, with a new freeze and fresh seeds.

- **The rule is FB2's IDK3, exactly.** k_ID(t) is used if an alarm block a exists, t − a < 3 and k_ID(t) ≠ `bank:OFF`; otherwise the arm uses W0F's key. Identification, carry, R1 and τ are as FB1, from frozen code.
  - No constant is re-tuned. Any change would make FB3 a new hypothesis, not a replication.
- **Arms:**
  - IDK3 (primary);
  - W0F, ORACLE, ID, IDK2 and IDK, as FB2;
  - AD3 and the strong fixed key, *reported only* as comparators on the same rows (Codex F04).
- **Decision:** FB2 §4, unchanged. ADVANCE = B1 ∧ B2 ∧ B3 ∧ B4 on IDK3, with d = arm − W0F over blocks 6–29.
  - B1: U_IN gap share ≥ 0.50 and one-sided exact sign p ≤ 0.05.
  - B2: U_OUT4 and U_OUT5 each pooled ≤ 0, every episode ≤ +12, every block ≤ +24.
  - B3: U_NEAR pooled ≤ 0, every episode ≤ +12.
  - B4: in-bank pooled ≤ 0, every episode ≤ +24, N_OFF and N_C pooled each ≤ 0.
  - **Any failure stops the line.** That includes a B4-only failure, now in the code and tested (Codex F07).
- **What ADVANCE permits:** drafting, for the owner's approval, the CONF1 plan, labelled "not independently reviewed". It is not a confirmation.

## 2. Panels (72 episodes, sizes as FB2)

| Panel | Episodes | Classes |
|---|---:|---|
| U_IN | 16 | weight 1–3 non-bank DESIGN classes, none of FB1's or FB2's, first 16 by SHA-256 of `fb3:in:<sorted supports>` |
| U_OUT4 | 12 | weight 4, none of FB1's or FB2's, `fb3:out4:` hash |
| U_OUT5 | 12 | weight 5, not ADAPT3's 400 and none of FB1's or FB2's, `fb3:out5:` hash |
| U_NEAR | 8 | X09, as FB2; safety gate only |
| In-bank | 24 | DB6 generators, as FB2 (AA 2, AB 3, BA 3, BB 3, S1 2, S4 2, N_C 2, N_OFF 4, RX 3) |

- **If a pool has too few unused classes,** the build stops and reports before the freeze. It does not reuse classes silently.
- **Codex F06 still applies:** the U_IN and OUT4 pools are ADAPT3 DESIGN pools. FB3's classes are new relative to FB1 and FB2, not to the whole catalogue.

## 3. The build (no sampling)

A new package, `outputs/qshift_fb3/`, on a new branch. P3, FB2 and every earlier folder stay as they are.

### A. The runner

The runner is a copy of P3, with module names kept, so a diff against `outputs/qshift_p3_runner/` shows each change. It adds:

1. **The step runs in its own process.** That process is fed only the partitions visible at t, which closes P3's main declared limit: a step reaching runner variables through `sys._getframe`.
2. **Tests for the last two mutation survivors:** `worker_plan_digest` and `broker_manifest_plan`, through a fake-study guarded run that swaps `PLAN.json` and `ATTEMPT.json` together mid-run.
3. **The 8 survivor tests** from `outputs/qshift_p3_mutation_v1/tests/`, carried over.
4. **A mutation re-run** on the changed runner, with the same harness and new mutants for the new code.

### B. The FB3 study module

It provides P3's entry points: `plan`, `sampler`, `step`, `decode`, `preflight`, `seed_keys`, `episodes` and `admit`.

- **It imports FB2's frozen core unchanged.** `fb2_core` and the DB6/DB8 code it uses are pinned by hash. Any line FB3 needs to change is marked and tested, as FB2 did.
- **P1-08, the trace schema:**
  - an exact per-block schema: block index, alarm block a, k_ID, and each arm's key;
  - exact block and arm counts;
  - a separate reconstruction module recomputes every IDK3, IDK2 and IDK key from the recorded ID and W0F keys and the alarm sequence. Admission checks it against the trace.
- **P1-11, the study identity:**
  - each arm's circuit, DEM, decoder backend and data identity are pinned in the freeze;
  - the stop rules of §1 are written into `admit`;
  - the preparation paths are tested on small deterministic fixtures.
- **F03: fidelity names its arms.** The freeze lists the exact arms each fidelity check compares, and the check asserts that coverage.
- **F05: estimands stated before the run:**
  - B1 is the pooled gap-recovery share and a directional sign test over episodes;
  - B2–B4 are observed caps on this sample, not population bounds;
  - an episode-level bootstrap interval for the B1 share is *reported only* and changes nothing.
- **F08 wording:** reports keep apart the OFF veto (which applies to ID's override), action-time correctness and pooled harm.

### C. Tests

The tests cover:
- the IDK truth table (expiry, OFF, re-alarm);
- IDK3 equals FB2's recorded keys on FB2's committed records;
- every gate, including the B4-only stop;
- class selection excludes FB1's, FB2's and ADAPT3's classes;
- fresh seeds disjoint from every inventory and from the spend registry;
- the trace schema and reconstruction;
- a full fake-study guarded run with admission.

The fake study uses numpy draws, not Stim.

### D. Optional second pass

A Claude reviewer started in a fresh context, without this conversation, reads the build against this plan and reports. It is **not independent**. It only checks for mistakes shared with the builder's reasoning. Its report is kept with the build.

## 4. Stages and approvals

| Stage | What happens | Sampling | Needs |
|---|---|---|---|
| 1 | Build and test (§3) | none | approval of this plan |
| 2 | **Fidelity:** FB2 dev RX_e1 on FB2's seeds. Every listed arm's keys, errors and archive bits must equal FB2's record, and IDK3's errors must equal FB2's. Also DB6 dev BB_e0 and U_e0, as FB2. | Stim on historical seeds only | **owner approval** |
| 3 | **Freeze:** manifest, runtime, fresh `qshift-fb3:dev` seeds (collision-screened), decision constants, panel list | none | Stage 2 passes |
| 4 | **Run:** one attempt of 72 episodes from the frozen commit, inside the P3 guard, 6 workers, about 12–15 h | 72 fresh episodes | **owner approval** |
| 5 | **Admit and analyse:** the analysis runs twice and must be byte-identical; the separate reconstruction must agree; then `FB3_RESULTS.md` | none | — |

- **Stops:**
  - Any stop, for any reason, after any record exists ends the attempt. A further attempt needs a new freeze and fresh seeds (ruling A, item 2). There is no fix-and-rerun.
  - If fidelity fails, the build stops before the freeze.
- **Results are committed locally.** Pushing, PRs and merges each need the owner's word, as always.

## 5. Decisions for the owner

1. **Panels:** classes new relative to FB1 and FB2, as in §2 (recommended), or FB2's own classes on fresh seeds (a closer replication, but it re-tests classes already seen).
2. **Second pass (§3.D):** yes (recommended; costs one review pass), or no.
3. **Step in its own process (§3.A.1):** before the run (recommended), or skipped, keeping P3's declared limit.

## 6. What FB3 cannot show

- **It is one development replication**, with the same limits as FB2:
  - one distance and one strength;
  - onsets from A only;
  - one look-alike (X09);
  - DESIGN pools shared with ADAPT3.
- **No population claim.** B2–B4 are caps on this sample.
- **Not independently reviewed.** Neither the runner nor the analysis has an outside check.

## Approval

- **2026-12-02, owner: "Approve as recommended".**
- This approves **Stage 1 only**, the build and tests, with no sampling. The three §5 choices are the recommended ones:
  1. classes new relative to FB1 and FB2;
  2. a second-pass review in a fresh context;
  3. the step in its own process.
- Stages 2 and 4 each still need the owner's separate approval.
- **2026-12-02, owner: "Full replay at admit".** This settles a cost problem found before building. P3 replays and re-decodes every episode in sequence, both when the run closes and at admission, about 86 h per pass for FB3.
  - FB3's runner keeps the full replay but runs it once, at admission, in parallel across episodes, before any score.
  - The run's own closing check re-runs every decision step and checks hashes and the ledger, without re-decoding.
  - Expected: about 13 h of run plus about 12 h of admission.
