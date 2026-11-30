# Owner decisions on PLAN_HELD_CONF1.md

**2026-11-29.** On commit `a978016ff`, the owner wrote: "Approve as recommended".

| §6 decision | Recorded as |
|---|---|
| 1. The plan | approved |
| 2. Review and P1 before the confirmation, or a waiver | **no waiver**: G1 (independent review of FB2) and G2 (v11 P1 checklist) come before CONF1 runs |
| 3. Panel sizes | FB2's: 72 episodes |
| 4. HELD | one shot: all of HELD for one confirmation, no development split |
| 5. Pushing | **not decided.** The plan made no recommendation, so nothing is pushed. G1 needs FB2's branch on GitHub for Codex. |

What this approval does not cover, since each needs its own approval: pushing, the CONF1 protocol (G3), opening HELD (G4), the build (G5) and the run (G6). HELD stays closed.

**2026-11-29, later.** The owner wrote "Push FB2 for review". `claude/qshift-fb2-protocol` was pushed at `1a6dcc6c2`, checked with `git ls-remote`. It carries its unpushed ancestors: ADAPT1, ADAPT2, ADAPT3 and FB1, 24 commits in all. No PR was opened. This branch (`claude/qshift-conf1-plan`) is not pushed.
