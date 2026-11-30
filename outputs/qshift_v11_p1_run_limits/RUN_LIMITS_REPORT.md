# v11 P1: whole-run limits (NEW-6, remaining part)

Base: hotfix 066c15289. Branch: `claude/qshift-v11-p1-run-limits`. New folder only; every earlier file is unchanged. **Claude's own work, not an independent audit.** No Stim sampling, experiment, sealed data or tuning. DB8 stays VOID under section 8 with descriptive numerical NO ADVANCE. CF2 stays NOT CONFIRMED. This is not an experimental GO.

## What it does (`guard11p1.py`)

| Checklist item | Implementation | Still open |
|---|---|---|
| Wall-clock limit from outside | covers the whole process tree, busy or stalled | per-study values |
| Memory limit | Windows caps the tree's total committed memory; a refused allocation ends the run even if the code swallows the error | measuring a real study in advance |
| Disk limit | run folder and log size, and free space, polled; checked before the start | polling can be overshot between polls; not a quota |
| Process-tree cleanup | Windows job object, entered before the first instruction, no breakaway; also when the guard is killed | processes created outside the tree (services, WMI, scheduled tasks) |
| Truthful record | `START.json`, then `GUARD.json`; `accepted()` admits only a clean run with no process left | not signed; someone with write access can forge it |

**The checklist item is not closed.** The study launcher does not exist yet, so nothing forces a study to use the guard, and no real study has been measured.

## Tests

22 tests with real processes. Each of ten deliberate faults in the guard makes a test fail: no kill on close, no memory cap, breakaway allowed, and time, leftover processes, memory messages, disk, free space, log size or the peak reading ignored. ("Time ignored" showed as a hang. The first try at "log size" only broke the file's syntax; redone properly, it is caught.)

## Found while testing

1. **Guard fault, fixed.** Windows lowers a job's process count slightly before a process has exited, so the guard could report "none remaining" early (2 of 25 tries). It now holds a handle to every process and waits. After the fix: 0 of 50.
2. **Hotfix test race, not fixed.** `test_10_late_commit_after_fence` reads a file that another process may still be writing. It failed **7 of 40 times without the guard**. `HOTFIX_REPORT.md` says 26 of 26; that run did not hit the race. `test_01` has the same pattern. It is a fault in the tests, not a shown fault in the lifecycle. The pushed hotfix is unchanged; `tests/run_hotfix.py` runs its tests with a wait for the file's text.

## Limits

Windows only. One host. A process started between the last listing and termination is ended by Windows but waited for only if it appears in a later listing. At most 4,096 processes are listed. The guard cannot judge what a run wrote.
