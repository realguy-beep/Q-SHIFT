"""Real Windows processes; synthetic work; no Stim. P2 copy of the P1 guard tests (5f0005e90), run against guard_p2.py.
Changed: clean runs bind (BIND.json); the suspend/assign/resume fault test is replaced by creation-time job tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
sys.path.insert(0, str(PKG))
import guard_p2 as G  # noqa: E402

MB = 1 << 20
LIM = {"seconds": 60, "memory": 800 * MB, "disk": 50 * MB, "free": 100 * MB, "poll": 0.1}
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
# a child that records its pid, then sleeps
SLEEP = "import os,sys,time; open(sys.argv[1],'w').write(str(os.getpid())); time.sleep(120)"
# starts a grandchild (argv[2:] = creation flags), waits until it runs, then runs argv[3]
# a clean child that binds a run identity into the guard record
BIND = "import sys,json; print('hi'); open(sys.argv[1],'x').write(json.dumps({'run_id':'r1'}))"
# the child's own immediate job: (flags, job memory), printed at its start
OWN_JOB = ("import ctypes as ct, ctypes.wintypes as wt, sys; sys.path.insert(0, sys.argv[1]); import guard_p2 as G\n"
           "k=ct.WinDLL('kernel32'); e=G._Ext(); k.QueryInformationJobObject.argtypes=[wt.HANDLE,ct.c_int,ct.c_void_p,wt.DWORD,ct.c_void_p]\n"
           "ok=k.QueryInformationJobObject(None,9,ct.byref(e),ct.sizeof(e),None); print('JOB',ok,e.basic.flags,e.job)")
TREE = ("import subprocess,sys,time,os\n"
        f"subprocess.Popen([sys.executable,'-c',{SLEEP!r},sys.argv[1]],creationflags=int(sys.argv[2]))\n"
        "while not os.path.exists(sys.argv[1]) or not open(sys.argv[1]).read(): time.sleep(.02)\n"
        "exec(sys.argv[3])\n")


def alive(pid):
    k = G._api()[0]
    h = k.OpenProcess(0x100000, False, pid)
    if not h:
        return False
    try:
        return k.WaitForSingleObject(h, 0) == 258
    finally:
        k.CloseHandle(h)


class Guard(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.run_dir, self.rec, self.pid = self.d / "run", self.d / "rec", self.d / "pid"

    def go(self, code, *args, **lim):
        self.run_dir.mkdir(exist_ok=True)
        return G.guard([sys.executable, "-c", code, *args], self.rec, self.run_dir, env=ENV, **{**LIM, **lim})

    def gone(self):
        self.assertFalse(alive(int(self.pid.read_text())))

    def rejected(self):
        with self.assertRaises(G.GuardError):
            G.accepted(self.rec)

    def test_clean_run(self):
        r = self.go("b=bytearray(60<<20); " + BIND, str(self.rec / "BIND.json"))
        self.assertEqual((r["state"], r["exit_code"], r["processes_remaining"]), ("ok", 0, 0))
        self.assertGreater(r["peak_job_memory"], 60 * MB)
        self.assertEqual(G.accepted(self.rec), r)
        self.assertEqual(r["bound"], {"run_id": "r1"})
        self.assertIn(b"hi", (self.rec / "output.log").read_bytes())
        self.assertNotIn("Users", (self.rec / "GUARD.json").read_text() + (self.rec / "START.json").read_text())

    def test_unbound_run_is_not_accepted(self):
        self.assertEqual(self.go("pass")["state"], "ok")
        self.rejected()

    def test_child_is_in_the_job_from_its_start(self):
        r = self.go(OWN_JOB, str(PKG))
        self.assertEqual(r["state"], "ok")
        out = (self.rec / "output.log").read_text()
        self.assertIn(f"JOB 1 {0x2200} {LIM['memory']}", out)

    def test_guard_dies_right_after_creating_the_child(self):
        """No step of start-up leaves the child outside the job: the guard exits at once after CreateProcess."""
        self.run_dir.mkdir()
        pidf = self.d / "childpid"
        code = (f"import os, sys; sys.path.insert(0,{str(PKG)!r}); import guard_p2 as G\n"
                "real = G.Proc.__init__\n"
                "def init(self, *a):\n"
                f"    real(self, *a); open({str(pidf)!r}, 'w').write(str(self.pid)); os._exit(9)\n"
                "G.Proc.__init__ = init\n"
                f"G.guard([sys.executable,'-c','import time; time.sleep(120)'],{str(self.rec)!r},{str(self.run_dir)!r},**{LIM!r})")
        p = subprocess.run([sys.executable, "-c", code], env=ENV, timeout=60)
        self.assertEqual(p.returncode, 9)
        pid = int(pidf.read_text())
        end = time.monotonic() + 10
        while alive(pid) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(alive(pid))
        self.assertFalse((self.rec / "GUARD.json").exists())
        self.rejected()

    def test_nonzero_exit(self):
        self.assertEqual(self.go("raise SystemExit(3)")["state"], "nonzero_exit")
        self.rejected()

    def test_time_limit_covers_a_busy_tree(self):
        t = time.monotonic()
        r = self.go(TREE, str(self.pid), "0", "while True: print('busy',flush=True); time.sleep(.05)", seconds=3)
        self.assertEqual((r["state"], r["processes_remaining"]), ("time_limit", 0))
        self.assertLess(time.monotonic() - t, 15)
        self.gone()
        self.rejected()

    def test_memory_limit(self):
        r = self.go("import time\nb=bytearray(900<<20); time.sleep(20)")
        self.assertEqual(r["state"], "memory_limit")
        self.rejected()

    def test_memory_limit_even_if_the_error_is_swallowed(self):
        r = self.go("try: b=bytearray(900<<20)\nexcept MemoryError: pass")
        self.assertEqual(r["state"], "memory_limit")
        self.rejected()

    def test_memory_limit_is_for_the_whole_tree(self):
        one = "import time; b=bytearray(300<<20); time.sleep(20)"
        r = self.go(f"import subprocess,sys\nps=[subprocess.Popen([sys.executable,'-c',{one!r}]) for _ in range(4)]\n[p.wait() for p in ps]")
        self.assertEqual((r["state"], r["processes_remaining"]), ("memory_limit", 0))

    def test_memory_peak_over_two_gigabytes(self):
        """ROB1's monitor read 1.34 GB for a run that needed more; this reading must be right above 2 GB."""
        r = self.go("b=bytearray(2500<<20); b[::4096]=b'x'*len(b[::4096])", memory=4000 * MB)
        self.assertEqual(r["state"], "ok")
        self.assertGreater(r["peak_job_memory"], 2500 * MB)
        self.assertLess(r["peak_job_memory"], 2700 * MB)

    def test_disk_limit(self):
        r = self.go("import sys,time\nf=open(sys.argv[1],'wb')\nwhile True: f.write(b'x'*(4<<20)); f.flush(); time.sleep(.05)",
                    str(self.run_dir / "big"))
        self.assertEqual(r["state"], "disk_limit")
        self.assertGreater(r["peak_disk"], 50 * MB)
        self.rejected()

    def test_output_counts_as_disk(self):
        self.assertEqual(self.go("import sys\nwhile True: sys.stdout.write('x'*(1<<20))")["state"], "disk_limit")

    def test_free_space_limit(self):
        real, n = G.shutil.disk_usage, []

        def usage(p):
            n.append(1)
            u = real(p)
            return u if len(n) < 4 else u._replace(free=LIM["free"] - 1)
        with patch.object(G.shutil, "disk_usage", usage):
            self.assertEqual(self.go("import time; time.sleep(60)")["state"], "free_space_limit")

    def test_free_space_before_start(self):
        with self.assertRaises(G.GuardError):
            self.go("pass", disk=10 ** 17)
        self.assertFalse(self.rec.exists())

    def test_left_over_process_is_not_success(self):
        for flags in (0, 0x8, 0x200):                          # normal, detached, new group
            with self.subTest(flags=flags):
                self.rec, self.pid = self.d / f"rec{flags}", self.d / f"pid{flags}"
                r = self.go(TREE, str(self.pid), str(flags), "pass")
                self.assertEqual((r["state"], r["exit_code"], r["processes_remaining"]), ("left_processes", 0, 0))
                self.gone()
                self.rejected()

    def test_breakaway_is_refused(self):
        r = self.go(TREE, str(self.pid), str(0x1000000), "pass")
        self.assertEqual(r["state"], "nonzero_exit")
        self.assertFalse(self.pid.exists())

    def test_guard_killed(self):
        """The guard dies without warning: Windows ends the whole tree, and no success record exists."""
        self.run_dir.mkdir()
        code = (f"import sys; sys.path.insert(0,{str(PKG)!r}); import guard_p2 as G\n"
                f"G.guard([sys.executable,'-c',{TREE!r},{str(self.pid)!r},'8','time.sleep(120)'],{str(self.rec)!r},{str(self.run_dir)!r},**{LIM!r})")
        p = subprocess.Popen([sys.executable, "-c", code], env=ENV)
        end = time.monotonic() + 30
        while not (self.pid.exists() and self.pid.read_text()):
            self.assertLess(time.monotonic(), end)
            time.sleep(0.05)
        self.assertTrue(alive(int(self.pid.read_text())))
        p.kill()
        p.wait(10)
        end = time.monotonic() + 10
        while alive(int(self.pid.read_text())) and time.monotonic() < end:
            time.sleep(0.05)
        self.gone()
        self.assertTrue((self.rec / "START.json").exists())
        self.assertFalse((self.rec / "GUARD.json").exists())
        self.rejected()

    def test_errors_inside_the_guard(self):
        for where, exc in (("messages", OSError("x")), ("active", G.GuardError("x")), ("messages", KeyboardInterrupt())):
            with self.subTest(f"{where} {type(exc).__name__}"):
                self.rec = self.d / f"rec_{where}_{type(exc).__name__}"
                made, real = [], G.Proc.__init__

                def init(p, *a):
                    real(p, *a)
                    made.append(p.pid)

                def fail(*a):
                    raise exc
                with patch.object(G.Job, where, fail), patch.object(G.Proc, "__init__", init), self.assertRaises(type(exc)):
                    self.go("import time; time.sleep(60)")
                end = time.monotonic() + 10
                while alive(made[0]) and time.monotonic() < end:
                    time.sleep(0.05)
                self.assertFalse(alive(made[0]))
                self.assertEqual(json.loads((self.rec / "GUARD.json").read_text())["state"], "guard_error")
                self.rejected()

    def test_impossible_memory_reading_is_not_success(self):
        for v in (0, 10 ** 15):
            self.rec = self.d / f"rec{v}"
            with patch.object(G.Job, "peak", lambda s, v=v: v):
                self.assertEqual(self.go("pass")["state"], "bad_memory_reading")
            self.rejected()

    def test_limits_must_read_back(self):
        real = G.Job._limits

        def lie(s):
            e = real(s)
            e.job += 1
            return e
        with patch.object(G.Job, "_limits", lie), self.assertRaises(G.GuardError):
            self.go("pass")
        self.rejected()

    def test_bad_arguments(self):
        for bad in ({"seconds": 0}, {"seconds": float("inf")}, {"seconds": float("nan")}, {"memory": -1}, {"memory": 1.5},
                    {"disk": True}, {"free": "9"}, {"poll": 60}):
            with self.subTest(bad), self.assertRaises(G.GuardError):
                self.go("pass", **bad)
        for rec in (self.run_dir, self.run_dir / "x", self.d):
            with self.subTest(str(rec)), self.assertRaises(G.GuardError):
                G.guard([sys.executable, "-c", "pass"], rec, self.run_dir, **LIM)
        self.assertFalse(self.rec.exists())

    def test_records_are_never_replaced(self):
        self.go("pass")
        before = {p.name: p.read_bytes() for p in self.rec.iterdir()}
        with self.assertRaises(FileExistsError):
            self.go("pass")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.rec.iterdir()})

    def test_edited_records_are_rejected(self):
        self.go(BIND, str(self.rec / "BIND.json"))
        good = json.loads((self.rec / "GUARD.json").read_text())
        G.accepted(self.rec)
        for k, v in (("state", "time_limit"), ("exit_code", 1), ("processes_remaining", 1), ("processes_remaining", None),
                     ("limits", {}), ("peak_job_memory", 0), ("processes", 0), ("schema", "x"), ("detail", "x"),
                     ("bound", None), ("seconds", 10 ** 9), ("seconds", "1"), ("peak_disk", -1), ("peak_disk", 10 ** 12)):
            (self.rec / "GUARD.json").write_text(json.dumps({**good, k: v}))
            with self.subTest(k):
                self.rejected()
        (self.rec / "GUARD.json").write_text("{")
        self.rejected()

    def test_hotfix_lifecycle_under_the_guard(self):
        """A real hotfix test run (supervisor, worker pool, kills, recovery) works inside the job."""
        t = HERE / "run_hotfix.py"
        self.run_dir.mkdir()
        r = G.guard([sys.executable, "-B", str(t)],
                    self.rec, self.run_dir, env=ENV, **{**LIM, "seconds": 400, "memory": 6000 * MB})
        out = (self.rec / "output.log").read_text(errors="replace")
        self.assertEqual(r["exit_code"], 0, out[-2000:])
        self.assertIn("Ran 26 tests", out)
        self.assertEqual(r["state"], "ok", r)

    def test_source(self):
        for p in PKG.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                b = p.read_bytes()
                self.assertNotIn(b"\r\n", b, p.name)
                for bad in (b"C:" + b"\\Users", b"LEN" + b"OVO"):
                    self.assertNotIn(bad, b)


if __name__ == "__main__":
    unittest.main()
