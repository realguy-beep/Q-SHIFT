"""P1 NEW-3 tests: the fixed launcher, preflight, and the environment checks, with real processes and a real git repo.

Each test builds a temporary repository holding copies of the lifecycle, strict, runkit, the launcher and a fake
study (numpy draws; Stim samplers blocked), commits it, commits a freeze directly above it, and launches with
`python -B -E -s`. No Stim sampling, no study data."""
from __future__ import annotations

import base64
import hashlib
import importlib.metadata as md
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
OUT = PKG.parent
sys.path[:0] = [str(PKG), str(OUT / "qshift_v11_p0_hotfix"), str(OUT / "qshift_decoder_bank_v11"), str(OUT / "qshift_decoder_bank_v8")]
import envcheck as E  # noqa: E402

COPY = {"outputs/qshift_v11_p0_hotfix/lifecycle11p0.py": OUT / "qshift_v11_p0_hotfix/lifecycle11p0.py",
        "outputs/qshift_decoder_bank_v11/strict.py": OUT / "qshift_decoder_bank_v11/strict.py",
        "outputs/qshift_decoder_bank_v8/runkit.py": OUT / "qshift_decoder_bank_v8/runkit.py",
        **{f"outputs/qshift_p1_launcher/{n}": PKG / n for n in ("envcheck.py", "study_p1.py", "launch_p1.py")},
        "outputs/qshift_p1_launcher/tests/fake_study.py": PKG / "tests/fake_study.py"}
ROOTS = ["outputs/qshift_p1_launcher", "outputs/qshift_p1_launcher/tests", "outputs/qshift_v11_p0_hotfix",
         "outputs/qshift_decoder_bank_v11", "outputs/qshift_decoder_bank_v8"]
T = "outputs/qshift_p1_launcher/tests/"
FREEZE = T + "FAKE_FREEZE.json"
ENTRY = {"job": "fake_study:job", "preflight": "fake_study:preflight", "seed_keys": "fake_study:seed_keys",
         "episodes": "fake_study:episodes", "admit": "fake_study:admit"}
PY = [sys.executable, "-B", "-E", "-s"]
LAUNCHER = "outputs/qshift_p1_launcher/launch_p1.py"


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def build_repo(base, entry=None, fixed=("bank:A", "bank:B"), learned="stop_run", mutate=None):
    repo = base / "repo"
    for rel, src in COPY.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(src.read_bytes())
    keys = [f"fake:{s}:e{e}:b{t}" for s, n in {"AA": 2, "BB": 1}.items() for e in range(n) for t in range(3)]
    (repo / T / "fake_seeds.json").write_text(json.dumps(
        {"seeds": {k: 1000 + i for i, k in enumerate(keys)}, "screened": {T + "fake_reserved.json": {"values": 2}}}))
    (repo / T / "fake_reserved.json").write_text(json.dumps({"seeds": {"x": 11, "y": 12}}))
    (repo / T / "fake_training.json").write_text(json.dumps({"t": 1}))
    (repo / ".gitattributes").write_text("* -text\n")
    git(repo.parent, "init", "-q", str(repo))
    for k, v in (("user.name", "test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false")):
        git(repo, "config", k, v)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "code")
    head = git(repo, "rev-parse", "HEAD")
    files = sorted(set(COPY) | {T + n for n in ("fake_seeds.json", "fake_reserved.json", "fake_training.json")})
    spec = dict(training=T + "fake_training.json", seeds=T + "fake_seeds.json", reserved_seeds=[T + "fake_reserved.json"],
                episodes={"AA": 2, "BB": 1}, workers=2, entry=entry or ENTRY, import_roots=ROOTS, fixed_keys=list(fixed),
                learned_key_rule=learned)
    code = ("import sys, json; sys.path[:0] = [r'%s/' + r for r in %r]; import study_p1 as S; "
            "sys.stdout.buffer.write(S.make_freeze(r'%s', %r, %r, imports=['fake_study'], **json.loads(sys.argv[1])))"
            % (repo.as_posix(), ROOTS, repo.as_posix(), head, files))
    raw = subprocess.run(PY + ["-c", code, json.dumps(spec)], capture_output=True, check=True, cwd=repo).stdout
    if mutate:
        fz = json.loads(raw)
        mutate(fz)
        raw = (json.dumps(fz, indent=1, sort_keys=True) + chr(10)).encode()
    (repo / FREEZE).write_bytes(raw)
    git(repo, "add", FREEZE)
    git(repo, "commit", "-q", "-m", "freeze")
    return repo, git(repo, "rev-parse", "HEAD")


def launch(repo, run, head, py=PY):
    p = subprocess.run(py + [str(repo / LAUNCHER), "launch", FREEZE, str(run), head], capture_output=True, text=True,
                       cwd=repo, timeout=600)
    return p.returncode, p.stdout + p.stderr


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p1l_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class LauncherTests(Base):
    def test_01_success_and_admission(self):
        repo, head = build_repo(self.tmp)
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertEqual(rc, 0, out[-3000:])
        self.assertIn("succeeded", out)
        dest = self.tmp / "admit.json"
        p = subprocess.run(PY + [str(repo / LAUNCHER), "admit", FREEZE, str(run), str(dest)], capture_output=True, text=True, cwd=repo)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        self.assertEqual(json.loads(dest.read_text())["n"], 3)

    def test_02_flags_required(self):
        """Without -E (or -B, -s) nothing is reserved."""
        repo, head = build_repo(self.tmp)
        for py in ([sys.executable, "-B", "-s"], [sys.executable, "-E", "-s"], [sys.executable, "-B", "-E"]):
            with self.subTest(py=py[1:]):
                run = self.tmp / ("run" + "".join(py[1:]))
                rc, out = launch(repo, run, head, py)
                self.assertNotEqual(rc, 0)
                self.assertIn("environment", out)
                self.assertFalse(run.exists())

    def test_03_stale_bytecode_refused(self):
        repo, head = build_repo(self.tmp)
        src = repo / T / "fake_study.py"
        c = Path(__import__("importlib.util").util.cache_from_source(str(src)))
        c.parent.mkdir(exist_ok=True)
        c.write_bytes(b"stale")
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertIn("cached bytecode exists", out)
        self.assertFalse(run.exists())

    def test_04_preflight_failure_refused(self):
        repo, head = build_repo(self.tmp, fixed=("bank:A", "bank:BROKEN"))
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertIn("bank:BROKEN: decoder did not build", out)
        self.assertFalse(run.exists())

    def test_05_unfrozen_entry_refused(self):
        """An entry point in a module that is not in the freeze's file list."""
        repo, head = build_repo(self.tmp, entry={**ENTRY, "job": "notfrozen:job"})
        (repo / T / "notfrozen.py").write_text("def job(ep, name):\n    pass\n")
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertTrue("not frozen" in out or "No module" in out, out[-1500:])
        self.assertFalse((run / "CLOSE.json").exists() and json.loads((run / "CLOSE.json").read_text())["outcome"] == "succeeded")

    def test_06_foreign_module_stops_before_first_draw(self):
        repo, head = build_repo(self.tmp, entry={**ENTRY, "job": "fake_study:job_sneaky"})
        (self.tmp / "outside").mkdir()
        (self.tmp / "outside" / "sneaky.py").write_text("X = 1\n")
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads((run / "CLOSE.json").read_text())["outcome"], "failed")
        events = [json.loads(x)["event"] for f in (run / "events").glob("*.jsonl") for x in f.read_text().splitlines() if x]
        self.assertNotIn("sampling_intent", events)
        self.assertNotIn("committed", events)

    def test_07_learned_key_rule_must_be_declared(self):
        repo, head = build_repo(self.tmp, learned="fallback_somewhere")
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertIn("learned-key rule", out)
        self.assertFalse(run.exists())

    def test_08_unfrozen_dependency_version_refused(self):
        """A distribution loaded by the study but missing from the freeze's list."""
        repo, head = build_repo(self.tmp, mutate=lambda fz: fz["dists"].pop("numpy"))
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertIn("distribution not frozen at this version: numpy", out)
        self.assertFalse(run.exists())


class UnitTests(Base):
    def test_launch_takes_no_callables(self):
        import study_p1 as S
        sig = inspect.signature(S.launch)
        self.assertEqual(list(sig.parameters), ["repo", "freeze_rel", "run_dir", "approved_head", "stall_timeout"])

    def test_interpreter_flags(self):
        ok = types.SimpleNamespace(dont_write_bytecode=1, ignore_environment=1, no_user_site=1)
        self.assertEqual(E.interpreter_problems(ok, None), [])
        for k in vars(ok):
            bad = types.SimpleNamespace(**{**vars(ok), k: 0})
            self.assertEqual(len(E.interpreter_problems(bad, None)), 1, k)
        self.assertEqual(len(E.interpreter_problems(ok, "x")), 1)

    def test_path(self):
        repo = self.tmp
        (repo / "a").mkdir()
        inst = [p for p in sys.path if p and Path(p).resolve().is_relative_to(Path(sys.base_prefix).resolve())]
        self.assertEqual(E.path_problems(repo, ["a"], [str(repo / "a"), *inst]), [])
        self.assertEqual(len(E.path_problems(repo, ["a"], [str(repo / "a"), "", *inst])), 1)
        self.assertEqual(len(E.path_problems(repo, ["a"], [str(repo / "a"), str(self.tmp.parent), *inst])), 1)
        self.assertEqual(len(E.path_problems(repo, ["a"], [*inst])), 1)

    def test_record_hash(self):
        """A distribution file is accepted only with the bytes its RECORD names."""
        site = self.tmp
        (site / "fakepkg.py").write_bytes(b"X = 1\n")
        h = base64.urlsafe_b64encode(hashlib.sha256(b"X = 1\n").digest()).rstrip(b"=").decode()
        di = site / "fakepkg-1.0.dist-info"
        di.mkdir()
        (di / "METADATA").write_text("Metadata-Version: 2.1\nName: fakepkg\nVersion: 1.0\n")
        (di / "RECORD").write_text(f"fakepkg.py,sha256={h},6\nfakepkg-1.0.dist-info/RECORD,,\n")
        d = md.PathDistribution(di)
        f = next(x for x in d.files if x.name == "fakepkg.py")
        self.assertTrue(E._record_ok(d, f, site / "fakepkg.py"))
        (site / "fakepkg.py").write_bytes(b"X = 2\n")
        self.assertFalse(E._record_ok(d, f, site / "fakepkg.py"))
        nohash = next(x for x in d.files if x.name == "RECORD")
        self.assertFalse(E._record_ok(d, nohash, di / "RECORD"))

    def test_module_outside_repo_and_install(self):
        p = self.tmp / "loose.py"
        p.write_text("X = 1\n")
        bad = E.origin_problems(self.tmp / "repo", {}, {}, modules=[p.resolve()])
        self.assertEqual(bad, ["module file belongs to no installed distribution: loose.py"])

    def test_repo_module_bytes(self):
        repo = self.tmp
        (repo / "m.py").write_text("X = 1\n")
        h = E.norm("m.py", b"X = 1\n")
        self.assertEqual(E.origin_problems(repo, {"m.py": h}, {}, modules=[(repo / "m.py").resolve()]), [])
        (repo / "m.py").write_text("X = 2\n")
        self.assertEqual(len(E.origin_problems(repo, {"m.py": h}, {}, modules=[(repo / "m.py").resolve()])), 1)
        self.assertEqual(len(E.origin_problems(repo, {}, {}, modules=[(repo / "m.py").resolve()])), 1)

    def test_stale_bytecode(self):
        repo = self.tmp
        (repo / "m.py").write_text("X = 1\n")
        self.assertEqual(E.stale_bytecode(repo, {"m.py": "x"}), [])
        c = Path(__import__("importlib.util").util.cache_from_source(str(repo / "m.py")))
        c.parent.mkdir()
        c.write_bytes(b"x")
        self.assertEqual(len(E.stale_bytecode(repo, {"m.py": "x"})), 1)


if __name__ == "__main__":
    os.environ.pop("PYTHONPATH", None)
    unittest.main()
