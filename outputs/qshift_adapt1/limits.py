"""Section 8 limits on this process: a Windows job (committed memory) and a wall-clock timer; the peak is read inside."""
from __future__ import annotations

import ctypes as ct
import ctypes.wintypes as wt
import os
import threading


class _Basic(ct.Structure):
    _fields_ = [("a", ct.c_int64), ("b", ct.c_int64), ("flags", wt.DWORD), ("mn", ct.c_size_t), ("mx", ct.c_size_t),
                ("active", wt.DWORD), ("aff", ct.c_size_t), ("pri", wt.DWORD), ("sch", wt.DWORD)]


class _Ext(ct.Structure):
    _fields_ = [("basic", _Basic), ("io", ct.c_uint64 * 6), ("proc", ct.c_size_t), ("job", ct.c_size_t),
                ("pp", ct.c_size_t), ("pj", ct.c_size_t)]


class _Pmc(ct.Structure):
    _fields_ = [("cb", wt.DWORD), ("pf", wt.DWORD)] + [(n, ct.c_size_t) for n in
                                                      ("pw", "w", "a", "b", "c", "d", "page", "peakpage", "priv")]


def _k():
    k = ct.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = wt.HANDLE, [ct.c_void_p, wt.LPCWSTR]
    k.GetCurrentProcess.restype = wt.HANDLE
    k.SetInformationJobObject.argtypes = [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD]
    k.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
    return k


def peak_bytes():
    ps = ct.WinDLL("psapi")
    ps.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ct.c_void_p, wt.DWORD]
    m = _Pmc()
    m.cb = ct.sizeof(m)
    if not ps.GetProcessMemoryInfo(_k().GetCurrentProcess(), ct.byref(m), m.cb):
        raise OSError("memory reading failed")
    return int(m.peakpage)


def enforce(memory, seconds):
    """Cap this process and its children; prove it by asking for more than the cap."""
    import numpy as np
    k = _k()
    e = _Ext()
    e.basic.flags, e.job, e.proc = 0x300, memory, memory       # process and whole job: a refused request must not count as peak
    h = k.CreateJobObjectW(None, None)
    if not (h and k.SetInformationJobObject(h, 9, ct.byref(e), ct.sizeof(e)) and
            k.AssignProcessToJobObject(h, k.GetCurrentProcess())):
        raise ct.WinError(ct.get_last_error())
    try:
        np.zeros(memory + (1 << 30), np.uint8)
    except MemoryError:
        pass
    else:
        raise RuntimeError("memory limit is not enforced")
    if peak_bytes() > memory:
        raise RuntimeError("the peak reading exceeds the limit")
    t = threading.Timer(seconds, lambda: os._exit(8))
    t.daemon = True
    t.start()
