# Plan: open HELD as rivals, then a confirmatory study of IDK3 (CONF1)

**Status: draft for the owner's approval.** Nothing in it is approved, built, computed or sampled, and HELD stays closed. It is not independently reviewed: one author (Claude).

This is the step FB2's ADVANCE permits (PROTOCOL_FB2.md §4): "drafting, for the owner's approval, a plan to open HELD as rivals, then a confirmatory study with fresh classes". It is a plan, not a protocol. Each stage below has its own document and its own approval.

DB8 remains VOID under its original Section 8. The retained descriptive numerical result remains NO ADVANCE. CF2 remains NOT CONFIRMED. CF1 and CF2 are never used for design; their seeds are used for screening only. X09 (U_NEAR) stays a safety gate. No seal, HIDDEN_COMMITMENT file or `R6_*` record is read. Nothing here is a GO, and Claude does not declare one.

## 1. Where the line stands

- **FB2-dev** (`../qshift_fb2/FB2_RESULTS.md`, local commit `1a6dcc6c2`): ADVANCE.
  - IDK3 uses the identified key only for the alarm block and the next two blocks, never adopts `bank:OFF`, and otherwise uses W0F's key.
  - Its results: B1 share 0.70 (sign p = 3.1e-5), B2 0 on both outside panels, B3 −895, B4 −8 with worst episode 0.
  - The rule was chosen after FB1. FB2 is its first test.
- **What every result so far leaves out: the HELD rivals.** The identification step (R1) chooses among OFF and 502 DESIGN and SEEN classes of weight 1–3.
  - IDENT1's split put about half the catalogue in HELD: 1,297 classes over weights 1–4.
  - By the published counts, that is about 501 weight-1–3 classes. The rest is weight 4, which R1 does not name. The exact numbers come from the split at the build.
  - No HELD class has ever been computed. So every naming and acceptance figure since ADAPT1 is optimistic, as each protocol said.
  - A real burst from a HELD class would meet a list that lacks it. With HELD added, a DESIGN burst could also be named as a nearby HELD class.

## 2. What "open HELD as rivals" means

- **Before anything is opened,** the rule is frozen in full: IDK3 exactly as FB2 (carry, R1 statistic and τ, H = 3, no OFF, W0F fallback).
- **Opening HELD** is a single step, with no sampling: compute what R1 needs for each HELD weight-1–3 class (its templates at the q grid, under the frozen code), and check that each class's L2 decoder builds.
  - Its output is a hashed, frozen candidate file: OFF plus all weight-1–3 classes.
  - **τ is not re-tuned for the larger list.** If the larger list breaks the rule, the confirmation will show it.
- **HELD then has two roles,** both fixed before it is opened:
  1. **Rivals:** R1 chooses among OFF and all weight-1–3 classes.
  2. **Fresh truths:** CONF1's U_IN and U_OUT4 truths are drawn from HELD classes that have never been used for anything.
- **HELD is opened once.** Nothing computed on HELD may change the rule, the criteria or the panels.

## 3. CONF1, the confirmatory study (outline; the protocol fixes the details)

- **Arm under test:** IDK3 only, against W0F, with ORACLE for the gap. ID and IDK are reported but cannot be proposed in its place: no alternatives in a confirmation.
- **Candidates:** OFF plus all weight-1–3 classes, from the frozen file of §2.
- **Panels** (sizes as FB2 unless the owner changes them; decision 3):

| Panel | Episodes | Truths | Chosen by |
|---|---|---|---|
| U_IN | 16 | HELD weight-1–3 classes, not a bank state's | first 16 by SHA-256 of `conf1:in:<sorted supports>` |
| U_OUT4 | 12 | HELD weight-4 classes (outside R1's list) | `conf1:out4:` hash |
| U_OUT5 | 12 | weight-5 classes not used by ADAPT3, FB1 or FB2 | `conf1:out5:` hash |
| U_NEAR | 8 | X09 | safety gate only |
| In-bank | 24 | DB6 generators, as FB2 | fresh draws |

- **Seeds:** a fresh namespace `qshift-conf1:conf`, screened against every inventory, including FB1, FB2, CF1 and CF2.
- **Criteria:** B1–B4 exactly as FB2. CONFIRMED = B1 ∧ B2 ∧ B3 ∧ B4 for IDK3; any failure = NOT CONFIRMED, and the line's next step goes back to the owner.
- **Also reported, changing nothing:** naming against the full list (right, wrong-accepted, rejected, and how often a HELD rival is named for a DESIGN burst), plus the FB2-style tables.
- **What CONFIRMED would mean:** the rule passes its predeclared harm and gain criteria on held-out classes, in simulation, at d = 5, one strength, onsets from A. It is not a hardware claim or a decoder-superiority claim, and not a GO.
- **Run:** one attempt, 72 episodes. Identification time grows with about twice the candidates, so the run is timed at the build. FB2 took 12.5 h, so expect more.

## 4. Gates before CONF1 can run

A confirmation is only as good as its execution evidence. The rules already in force say a sampled study after IDENT1 needs "the P1 items closed, independent verification, its own protocol and approval" (PROTOCOL_IDENT1.md §11). Today:

| Gate | State | Who |
|---|---|---|
| G1. Independent review of FB2 (protocol, code, records, analysis) | not started; FB2 is local only | Codex; pushing FB2's branch needs the owner's approval |
| G2. v11 P1 checklist (`qshift_v11_p0_hotfix/STUDY_INTEGRATION_CHECKLIST.md`) | all open; the run-limits guard is on an unmerged local branch | Claude builds; Codex verifies |
| G3. CONF1 protocol frozen before HELD is opened | not written | Claude drafts; owner approves; Codex reviews |
| G4. Open HELD (§2) | closed | owner approval, once |
| G5. CONF1 build, fidelity (FB2's RX_e1 on FB2's seeds with the DESIGN-only list must equal FB2's record), freeze | not built | owner approval |
| G6. The single CONF1 run | — | owner approval |

- FB1 and FB2 ran with the v11 lifecycle review waived. **This plan recommends not waiving G1 and G2 for a confirmation:** a confirmatory result resting on one author and an unverified runner would be weak evidence.
- If the owner waives them anyway, CONF1's results must say so in their first line.

## 5. Order

1. Owner decides §6 and approves this plan, or changes it.
2. Push FB2's branch for Codex's review, if approved (G1). Meanwhile Claude works on the P1 items in their own branch (G2).
3. Draft PROTOCOL_CONF1.md; owner approval; Codex review (G3).
4. Build CONF1 on DESIGN only, with a fidelity gate and tests. Freeze. HELD stays closed throughout.
5. Open HELD once (G4). Freeze the candidate file and the drawn truth classes; record hashes.
6. Single run (G6), analysis twice and byte-identical, results committed locally.

## 6. Decisions for the owner

1. **Approve this plan,** or change it.
2. **Independent review and P1 before the confirmation (recommended), or a waiver.** A waiver is faster by days, but the confirmation would carry "not independently verified" in its first line.
3. **Panel sizes.** Same as FB2 (72 episodes, about 12–20 h) is recommended. A larger U_IN panel (24) would tighten B1, whose FB2 share (0.70) is 0.20 above the bar, and adds about 3–4 h.
4. **One shot on HELD (recommended), or split HELD.** In the second option, HELD is split by hash into a development half (a check of naming with rivals first) and a confirmation half. The first preserves all of HELD for one confirmation. The second spends half the fresh classes and an extra run, but could catch a rival problem before the confirmation is used up.
5. **Pushing:** whether FB1's and FB2's local branches go to GitHub for review.

## 7. Risks

- **Rival confusion.** With twice the candidates, R1 may name DESIGN or HELD bursts as their neighbours more often. IDK3's harm caps (B2–B4) and the three-block limit bound the damage, but B1 may fall below 0.50. This is the main way CONF1 can fail.
- **HELD decoders.** If some HELD classes' decoders do not build, those classes are skipped as truths by a predeclared rule and stay as rivals. None failed in DESIGN.
- **Run time.** Doubling the candidates can roughly double identification time; this is measured at the build. A run longer than about one day would be split into two declared halves only if the protocol says so before the freeze.
- **The laptop.** FB2 lost 3.5 h to a battery sleep. The run needs mains power, and a shutdown voids the attempt.
