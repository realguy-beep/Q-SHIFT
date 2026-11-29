"""P1 part 4 (Codex v11 checklist item 5, NEW-6): the whole-run guard wired into the study launcher.

guard11p1.py is copied unchanged from claude/qshift-v11-p1-run-limits (5f0005e90). This module binds it to a study:

  - The freeze carries the limits: {"seconds", "memory", "disk", "free"}, whole positive numbers (seconds, bytes).
  - `launch_p1.py run` is the only way to start a study. It verifies the freeze, then runs `launch_p1.py launch` as
    the guard's child under exactly the frozen limits. The guard's record goes into the attempt's ledger folder,
    `<ledger>/guard/`, which is outside the run folder and can be created only once.
  - `launch_p1.py launch`, before it claims the attempt, refuses unless
      * the ledger's guard record exists, is still open, and names the frozen limits;
      * its parent process is the guard that wrote that record;
      * Windows reports that it runs in a job whose limits are the guard's: job memory equal to the frozen memory,
        kill-on-close set, no breakaway allowed.
    A refused launch claims nothing, so it does not spend the seed inventory.
  - Admission after the run (`launch_p1.py admit`) also requires `guard11p1.accepted` on that record (clean exit, no
    limit reached, no process left, a sane memory reading) and the frozen limits in it, and reports the measured peaks.

Limits: Windows only. A process that imitates the guard (writes the record, creates a job with the same limits and
starts the launcher) passes these checks; they stop accidental or unguarded starts, not forgery. Bytes the study
writes outside the run folder and the guard record (the ledger's seed files) are not counted towards the disk limit."""
from __future__ import annotations

import ctypes as ct
import ctypes.wintypes as wt
import json
import os
import sys
from pathlib import Path

import guard11p1 as G
from strict import need

FIELDS = ("seconds", "memory", "disk", "free")
POLL = 0.25
FLAGS = 0x200 | 0x2000          # JOB_OBJECT_LIMIT_JOB_MEMORY | KILL_ON_JOB_CLOSE, and nothing else (no breakaway)


def check_limits(lim):
    need(isinstance(lim, dict) and set(lim) == set(FIELDS), "limits: fields")
    need(all(type(lim[k]) is int and lim[k] > 0 for k in FIELDS), "limits must be positive whole numbers")
    try:
        G.check_limits(lim["seconds"], lim["memory"], lim["disk"], lim["free"], POLL)
    except G.GuardError as ex:
        need(False, f"limits: {ex}")


def record_dir(ledger_d):
    return Path(ledger_d) / "guard"


def own_job():
    """-> (limit flags, job memory limit) of this process's immediate job, or None when it is in no job."""
    k = ct.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wt.HANDLE
    k.IsProcessInJob.restype, k.IsProcessInJob.argtypes = wt.BOOL, [wt.HANDLE, wt.HANDLE, ct.POINTER(wt.BOOL)]
    k.QueryInformationJobObject.restype = wt.BOOL
    k.QueryInformationJobObject.argtypes = [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD, ct.c_void_p]
    b = wt.BOOL()
    if not k.IsProcessInJob(k.GetCurrentProcess(), None, ct.byref(b)):
        raise ct.WinError(ct.get_last_error())
    if not b.value:
        return None
    e = G._Ext()                 # with a NULL handle Windows answers for the calling process's immediate job
    if not k.QueryInformationJobObject(None, 9, ct.byref(e), ct.sizeof(e), None):
        raise ct.WinError(ct.get_last_error())
    return int(e.basic.flags), int(e.job)


def inside_guard(ledger_d, lim):
    """Raises Invalid unless this process was started by the guard for this attempt, under the frozen limits."""
    need(sys.platform == "win32", "the guard is Windows only")
    rec = record_dir(ledger_d)
    try:
        start = json.loads((rec / "START.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        start = None
    need(isinstance(start, dict), "not started by the guard: no guard record for this attempt (use `launch_p1.py run`)")
    need(not (rec / "GUARD.json").exists(), "the guard record for this attempt is already closed")
    need(start.get("schema") == G.SCHEMA and start.get("limits") == {**lim, "poll": POLL},
         "the guard's limits differ from the freeze")
    need(start.get("guard_pid") == os.getppid(), "not started by the guard: parent process")
    got = own_job()
    need(got is not None, "not started by the guard: not in a job object")
    need(got == (FLAGS, lim["memory"]), f"the job's limits differ from the guard's: {got}")


def run(argv, ledger_d, run_dir, lim):
    """The guard, with the frozen limits, around argv. -> the guard's record."""
    check_limits(lim)
    return G.guard(argv, record_dir(ledger_d), run_dir, poll=POLL, **lim)


def accepted(ledger_d, lim):
    """The guard's record of a clean run under the frozen limits. -> its measured figures."""
    try:
        g = G.accepted(record_dir(ledger_d))
    except G.GuardError as ex:
        need(False, f"guard: {ex}")
    need(g["limits"] == {**lim, "poll": POLL}, "guard: the record's limits differ from the freeze")
    return {k: g[k] for k in ("seconds", "peak_job_memory", "peak_disk", "processes")}
