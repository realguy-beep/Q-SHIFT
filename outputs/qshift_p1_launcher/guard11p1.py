"""Whole-run limits enforced from outside (P1, NEW-6 remaining part). Windows only; synthetic use only so far.

A command runs inside a Windows job object, with every process it starts:
  - the wall-clock limit covers the whole run, not only a stall;
  - committed memory of the whole tree is capped by Windows, and any refused allocation ends the run;
  - bytes written below the run folder and free disk space are watched (polled, so they can be overshot between polls);
  - when the run ends for any reason, or the guard itself dies, Windows ends every process in the job.
Success needs: exit code 0, no limit reached, no process left over, and a sane memory reading. The guard says nothing
about the content of a run; lifecycle11p0 and its admission checks do that."""
from __future__ import annotations

import ctypes as ct
import ctypes.wintypes as wt
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = "qshift-v11-p1-guard-1"
KILL_CODE = 0x51534754
CREATE_SUSPENDED = 0x4
MSG_JOB_MEMORY = 10
MSG_PROCESS_MEMORY = 9


class GuardError(RuntimeError):
    pass


class _Basic(ct.Structure):
    _fields_ = [("a", ct.c_int64), ("b", ct.c_int64), ("flags", wt.DWORD), ("mn", ct.c_size_t), ("mx", ct.c_size_t),
                ("active", wt.DWORD), ("affinity", ct.c_size_t), ("priority", wt.DWORD), ("sched", wt.DWORD)]


class _Ext(ct.Structure):
    _fields_ = [("basic", _Basic), ("io", ct.c_uint64 * 6), ("process", ct.c_size_t), ("job", ct.c_size_t),
                ("peak_process", ct.c_size_t), ("peak_job", ct.c_size_t)]


class _Account(ct.Structure):
    _fields_ = [("t", ct.c_int64 * 4), ("faults", wt.DWORD), ("total", wt.DWORD), ("active", wt.DWORD), ("killed", wt.DWORD)]


class _Port(ct.Structure):
    _fields_ = [("key", ct.c_void_p), ("port", wt.HANDLE)]


def _api():
    if sys.platform != "win32":
        raise GuardError("Windows only")
    k = ct.WinDLL("kernel32", use_last_error=True)
    n = ct.WinDLL("ntdll")
    for f, res, args in (("CreateJobObjectW", wt.HANDLE, [ct.c_void_p, wt.LPCWSTR]),
                         ("SetInformationJobObject", wt.BOOL, [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD]),
                         ("QueryInformationJobObject", wt.BOOL, [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD, ct.c_void_p]),
                         ("AssignProcessToJobObject", wt.BOOL, [wt.HANDLE, wt.HANDLE]),
                         ("IsProcessInJob", wt.BOOL, [wt.HANDLE, wt.HANDLE, ct.POINTER(wt.BOOL)]),
                         ("TerminateJobObject", wt.BOOL, [wt.HANDLE, wt.UINT]),
                         ("CloseHandle", wt.BOOL, [wt.HANDLE]), ("OpenProcess", wt.HANDLE, [wt.DWORD, wt.BOOL, wt.DWORD]),
                         ("WaitForSingleObject", wt.DWORD, [wt.HANDLE, wt.DWORD]),
                         ("CreateIoCompletionPort", wt.HANDLE, [wt.HANDLE, wt.HANDLE, ct.c_size_t, wt.DWORD]),
                         ("GetQueuedCompletionStatus", wt.BOOL,
                          [wt.HANDLE, ct.POINTER(wt.DWORD), ct.POINTER(ct.c_size_t), ct.POINTER(ct.c_void_p), wt.DWORD])):
        g = getattr(k, f)
        g.restype, g.argtypes = res, args
    n.NtResumeProcess.restype, n.NtResumeProcess.argtypes = ct.c_long, [wt.HANDLE]
    return k, n


class Job:
    def __init__(self, memory):
        self.k, self.n = _api()
        self.h = self._need(self.k.CreateJobObjectW(None, None))          # handle is not inheritable
        self.port = self._need(self.k.CreateIoCompletionPort(wt.HANDLE(-1), None, 0, 1))
        e = _Ext()
        e.basic.flags = 0x200 | 0x2000                                     # job memory, kill on close; no breakaway
        e.job = memory
        self._need(self.k.SetInformationJobObject(self.h, 9, ct.byref(e), ct.sizeof(e)))
        p = _Port(None, self.port)
        self._need(self.k.SetInformationJobObject(self.h, 7, ct.byref(p), ct.sizeof(p)))
        got = self._limits()
        if got.basic.flags != 0x2200 or got.job != memory:
            raise GuardError("the limits read back differ from those set")

    @staticmethod
    def _need(x):
        if not x:
            raise ct.WinError(ct.get_last_error())
        return x

    def _limits(self):
        e = _Ext()
        self._need(self.k.QueryInformationJobObject(self.h, 9, ct.byref(e), ct.sizeof(e), None))
        return e

    def add(self, process):
        self._need(self.k.AssignProcessToJobObject(self.h, process))
        b = wt.BOOL()
        self._need(self.k.IsProcessInJob(process, self.h, ct.byref(b)))
        if not b.value:
            raise GuardError("the process is not in the job")

    def resume(self, process):
        if self.n.NtResumeProcess(process) != 0:
            raise GuardError("the process could not be resumed")

    def account(self):
        a = _Account()
        self._need(self.k.QueryInformationJobObject(self.h, 1, ct.byref(a), ct.sizeof(a), None))
        return a

    def active(self):
        return int(self.account().active)

    def total(self):
        return int(self.account().total)

    def peak(self):
        return int(self._limits().peak_job)

    def messages(self, wait_ms):
        """Every message waiting; blocks at most wait_ms for the first."""
        out = []
        while True:
            code, key, ov = wt.DWORD(), ct.c_size_t(), ct.c_void_p()
            if not self.k.GetQueuedCompletionStatus(self.port, ct.byref(code), ct.byref(key), ct.byref(ov), wait_ms):
                err = ct.get_last_error()
                if err == 258:                                             # wait timed out
                    return out
                raise ct.WinError(err)
            out.append(code.value)
            wait_ms = 0

    def terminate(self, seconds=30):
        """End every process and wait until Windows reports none."""
        # Windows lowers the job's count a moment before a process has fully exited, so hold a handle to each and wait.
        end, held = time.monotonic() + seconds, []
        try:
            held += self._handles()
            self._need(self.k.TerminateJobObject(self.h, KILL_CODE))
            while True:
                held += self._handles()
                if not self.active() and all(self.k.WaitForSingleObject(h, 0) == 0 for h in held):
                    return
                if time.monotonic() > end:
                    raise GuardError("processes remain after termination")
                time.sleep(0.02)
        finally:
            for h in held:
                self.k.CloseHandle(h)

    def pids(self):
        class Ids(ct.Structure):
            _fields_ = [("assigned", wt.DWORD), ("n", wt.DWORD), ("id", ct.c_size_t * 4096)]
        x = Ids()
        self._need(self.k.QueryInformationJobObject(self.h, 3, ct.byref(x), ct.sizeof(x), None))
        return list(x.id[:x.n])

    def _handles(self):
        """Handles to the job's processes. A pid that was reused by a process outside the job is skipped."""
        out = []
        for pid in self.pids():
            h = self.k.OpenProcess(0x100000 | 0x1000, False, pid)
            if not h:
                if ct.get_last_error() == 87:                              # already gone
                    continue
                raise ct.WinError(ct.get_last_error())
            b = wt.BOOL()
            if self.k.IsProcessInJob(h, self.h, ct.byref(b)) and b.value:
                out.append(h)
            else:
                self.k.CloseHandle(h)
        return out

    def close(self):
        for a in ("h", "port"):
            v, _ = getattr(self, a), setattr(self, a, None)
            if v:
                self.k.CloseHandle(v)


def folder_bytes(root):
    total = 0
    stack = [Path(root)]
    while stack:
        with os.scandir(stack.pop()) as it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
                    else:
                        total += os.stat(e.path, follow_symlinks=False).st_size     # not the cached directory entry
                except FileNotFoundError:                                  # renamed or removed while being listed
                    continue
    return total


def _write(path, doc):
    """Whole record, flushed, then renamed. Never replaces."""
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "xb") as f:
        f.write((json.dumps(doc, indent=1, sort_keys=True) + "\n").encode())
        f.flush()
        os.fsync(f.fileno())
    os.rename(tmp, path)                                                   # on Windows this fails if path exists


def check_limits(seconds, memory, disk, free, poll):
    for nm, v in (("seconds", seconds), ("memory", memory), ("disk", disk), ("free", free), ("poll", poll)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise GuardError(f"limit {nm} must be a positive number")
    for nm, v in (("memory", memory), ("disk", disk), ("free", free)):
        if not isinstance(v, int):
            raise GuardError(f"limit {nm} must be whole bytes")
    if poll > 5:
        raise GuardError("poll interval is too long")


def guard(argv, record_dir, run_dir, *, seconds, memory, disk, free, poll=0.25, env=None):
    """Run argv under the limits. record_dir must be new and outside run_dir. -> the record (also GUARD.json).

    The state is `ok` only for a clean run. START.json without GUARD.json means that the guard died."""
    check_limits(seconds, memory, disk, free, poll)
    rec, run = Path(record_dir).resolve(), Path(run_dir).resolve()
    if rec == run or rec.is_relative_to(run) or run.is_relative_to(rec):
        raise GuardError("the record folder and the run folder must be apart")
    run.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(run.parent).free < free + disk:
        raise GuardError("not enough free disk space for the limit and the reserve")
    rec.mkdir(parents=True, exist_ok=False)
    limits = {"seconds": seconds, "memory": memory, "disk": disk, "free": free, "poll": poll}
    # Not the command line or paths: they can hold personal details.
    _write(rec / "START.json", {"schema": SCHEMA, "limits": limits, "guard_pid": os.getpid()})
    state, detail, code, peak_disk, processes, peak = "guard_error", None, None, 0, 0, 0
    remaining, t0, job, p = None, time.monotonic(), None, None
    try:
        job = Job(memory)
        with open(rec / "output.log", "xb") as log:
            p = subprocess.Popen([str(a) for a in argv], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 env=env, creationflags=CREATE_SUSPENDED)
            h = wt.HANDLE(int(p._handle))
            job.add(h)                                                     # before its first instruction
            job.resume(h)
            while True:
                msgs = job.messages(int(poll * 1000))
                used = folder_bytes(run) if run.exists() else 0
                used += folder_bytes(rec)
                peak_disk = max(peak_disk, used)
                code = p.poll()
                if MSG_JOB_MEMORY in msgs or MSG_PROCESS_MEMORY in msgs:
                    state = "memory_limit"
                elif time.monotonic() - t0 > seconds:
                    state = "time_limit"
                elif used > disk:
                    state = "disk_limit"
                elif shutil.disk_usage(run.parent).free < free:
                    state = "free_space_limit"
                elif code is not None:
                    state = "exited"
                else:
                    continue
                break
            # A limit can be reached between the last poll and the exit.
            if state == "exited" and {MSG_JOB_MEMORY, MSG_PROCESS_MEMORY} & set(job.messages(0)):
                state = "memory_limit"
            left = job.active()
            if state == "exited":
                state = "nonzero_exit" if code else "left_processes" if left else "ok"
            job.terminate()
            remaining = job.active()
            code = p.wait(30)
            processes, peak = job.total(), job.peak()
            if state == "ok" and not 0 < peak <= memory:                   # an impossible reading is not a pass
                state, detail = "bad_memory_reading", str(peak)
    except BaseException as e:
        state, detail = "guard_error", f"{type(e).__name__}"
        raise
    finally:
        try:
            if job is not None:
                try:
                    job.terminate()
                    remaining = job.active()
                finally:
                    job.close()                                            # kill on close, even if terminate failed
            if p is not None and p.poll() is None:                         # assigned to no job: ended directly
                p.kill()
                p.wait(30)
        except BaseException as e:
            state, detail = "guard_error", f"{type(e).__name__} while ending processes"
            raise
        finally:
            doc = {"schema": SCHEMA, "state": state, "detail": detail, "exit_code": code, "seconds": round(time.monotonic() - t0, 3),
                   "limits": limits, "peak_job_memory": peak, "peak_disk": peak_disk, "processes": processes,
                   "processes_remaining": remaining}
            _write(rec / "GUARD.json", doc)
    return doc


def accepted(record_dir):
    """The record of a clean run, or an error. Both files must exist, agree and show no process left."""
    rec = Path(record_dir)
    try:
        a = json.loads((rec / "START.json").read_text(encoding="utf-8"))
        b = json.loads((rec / "GUARD.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise GuardError("guard records are missing or damaged") from e
    if not (a.get("schema") == b.get("schema") == SCHEMA and a.get("limits") == b.get("limits") and b.get("state") == "ok"
            and b.get("exit_code") == 0 and b.get("processes_remaining") == 0 and b.get("detail") is None
            and type(b.get("processes")) is int and b["processes"] >= 1
            and type(b.get("peak_job_memory")) is int and 0 < b["peak_job_memory"] <= b["limits"]["memory"]):
        raise GuardError("not a clean guarded run")
    return b
