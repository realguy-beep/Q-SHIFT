"""P3 guard binding, from P2 (Codex P1-05, P1-10; P2 review), on guard_p2.py.

P3: the child's TEMP and TMP point inside its guard record (counted towards the disk limit); `accepted` requires
BIND.json to exist and equal the record's "bound". Writes elsewhere on disk are not counted: the guard is not a
file-system sandbox.

Two guarded phases, each with its own record folder under the attempt's ledger folder:
  <ledger>/guard/        the run: `launch_p2.py run` starts `launch` as the guard's child. No study code runs before
                         the guard starts: the outer command reads only the committed freeze.
  <ledger>/admit/<n>/    each admission: `launch_p2.py admit` starts `admit-inner` the same way.
The child refuses to proceed unless the record is open, names the frozen limits, its parent is the guard that wrote it,
and its own immediate job has the guard's limits. At its end the child binds its identity into the record (BIND.json):
the run binds run id, outcome and closing hash; an admission binds the run id and the digest of its output. The ledger
and the spend registry count towards the disk limit.

Limits: Windows only. A process that imitates the guard passes these checks; they stop accidental or unguarded
starts, not forgery."""
from __future__ import annotations

import ctypes as ct
import ctypes.wintypes as wt
import json
import os
import sys
from pathlib import Path

import guard_p2 as G
from strict import jbytes, need

FIELDS = ("seconds", "memory", "disk", "free")
POLL = 0.25
FLAGS = 0x200 | 0x2000          # job memory limit and kill-on-close; no breakaway


def check_limits(lim):
    need(isinstance(lim, dict) and set(lim) == set(FIELDS), "limits: fields")
    need(all(type(lim[k]) is int and lim[k] > 0 for k in FIELDS), "limits must be positive whole numbers")
    try:
        G.check_limits(lim["seconds"], lim["memory"], lim["disk"], lim["free"], POLL)
    except G.GuardError as ex:
        need(False, f"limits: {ex}")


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
    e = G._Ext()
    if not k.QueryInformationJobObject(None, 9, ct.byref(e), ct.sizeof(e), None):
        raise ct.WinError(ct.get_last_error())
    return int(e.basic.flags), int(e.job)


def inside_guard(rec, lim):
    """Raises Invalid unless this process was started by the guard that keeps `rec`, under the frozen limits."""
    need(sys.platform == "win32", "the guard is Windows only")
    rec = Path(rec)
    try:
        start = json.loads((rec / "START.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        start = None
    need(isinstance(start, dict), "not started by the guard: no guard record (use `launch_p2.py run` or `admit`)")
    need(not (rec / "GUARD.json").exists() and not (rec / "BIND.json").exists(), "the guard record is already closed")
    need(start.get("schema") == G.SCHEMA and start.get("limits") == {**lim, "poll": POLL},
         "the guard's limits differ from the freeze")
    need(start.get("guard_pid") == os.getppid(), "not started by the guard: parent process")
    got = own_job()
    need(got is not None, "not started by the guard: not in a job object")
    need(got == (FLAGS, lim["memory"]), f"the job's limits differ from the guard's: {got}")


def run(argv, rec, run_dir, lim, watch):
    check_limits(lim)
    tmp = str(Path(rec).resolve() / "tmp")
    env = {**os.environ, "TEMP": tmp, "TMP": tmp}
    return G.guard(argv, rec, run_dir, poll=POLL, watch=watch, env=env, **lim)


def bind(rec, doc):
    import ledger2 as L
    L.write_new(Path(rec) / "BIND.json", jbytes(doc))


def accepted(rec, lim):
    """The guard's record of a clean, bound run under the frozen limits. -> the record."""
    try:
        g = G.accepted(rec)
    except G.GuardError as ex:
        need(False, f"guard: {ex}")
    need(g["limits"] == {**lim, "poll": POLL}, "guard: the record's limits differ from the freeze")
    try:
        bound = json.loads((Path(rec) / "BIND.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        bound = None
    need(bound is not None and bound == g["bound"], "guard: BIND.json differs from the record's binding")
    return g
