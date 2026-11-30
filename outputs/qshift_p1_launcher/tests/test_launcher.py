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
        **{f"outputs/qshift_p1_launcher/{n}": PKG / n
           for n in ("envcheck.py", "ledger.py", "evidence.py", "scorer.py", "guard11p1.py", "guarded.py", "replay.py", "study_p1.py",
                     "launch_p1.py")},
        "outputs/qshift_p1_launcher/tests/fake_study.py": PKG / "tests/fake_study.py"}
ROOTS = ["outputs/qshift_p1_launcher", "outputs/qshift_p1_launcher/tests", "outputs/qshift_v11_p0_hotfix",
         "outputs/qshift_decoder_bank_v11", "outputs/qshift_decoder_bank_v8"]
T = "outputs/qshift_p1_launcher/tests/"
FREEZE = T + "FAKE_FREEZE.json"
ENTRY = {"job": "fake_study:job", "preflight": "fake_study:preflight", "seed_keys": "fake_study:seed_keys",
         "episodes": "fake_study:episodes", "plan": "fake_study:plan", "admit": "fake_study:admit",
         "replay": "fake_study:replay"}
DECISIONS = {"control": {"g": [0, 1000000], "p_hat": [0.0, 1.0], "agree": [0.0, 1.0]}}
PY = [sys.executable, "-B", "-E", "-s"]
LAUNCHER = "outputs/qshift_p1_launcher/launch_p1.py"
MB = 1 << 20
LIMITS = {"seconds": 1200, "memory": 3072 * MB, "disk": 200 * MB, "free": 1024 * MB}


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def build_repo(base, entry=None, fixed=("bank:A", "bank:B"), learned="stop_run", mutate=None, limits=None):
    repo = base / "repo"
    for rel, src in COPY.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(src.read_bytes())
    keys = [f"fake:{s}:e{e}:b{t}:{p}" for s, n in {"AA": 2, "BB": 1}.items() for e in range(n) for t in range(3)
            for p in ("det", "lab", "eval")]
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
                learned_key_rule=learned, limits=limits or LIMITS, replay={"decisions": DECISIONS})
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


def ledger_of(repo):
    import ledger as L
    fz = json.loads((repo / FREEZE).read_text())
    return L.ledger_dir(repo, fz["files"][fz["seeds"]])


def guard_log(repo):
    f = ledger_of(repo) / "guard" / "output.log"
    return f.read_text(errors="replace") if f.exists() else ""


def launch(repo, run, head, py=PY, cmd="run"):
    """The guarded start (`run`), or with cmd="launch" the launcher started directly. -> (exit code, all output)."""
    p = subprocess.run(py + [str(repo / LAUNCHER), cmd, FREEZE, str(run), head], capture_output=True, text=True,
                       cwd=repo, timeout=1500)
    return p.returncode, p.stdout + p.stderr + guard_log(repo)


def guard_record(repo):
    return json.loads((ledger_of(repo) / "guard" / "GUARD.json").read_text())


def admit_cmd(repo, run, dest):
    return subprocess.run(PY + [str(repo / LAUNCHER), "admit", FREEZE, str(run), str(dest)], capture_output=True,
                          text=True, cwd=repo)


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
        adm = json.loads(dest.read_text())
        self.assertEqual(adm["n"], 3)
        g = adm["provenance"]["guard"]
        self.assertEqual(guard_record(repo)["state"], "ok")
        self.assertTrue(0 < g["peak_job_memory"] <= LIMITS["memory"] and 0 < g["peak_disk"] <= LIMITS["disk"], g)
        self.assertGreaterEqual(g["processes"], 3)          # the launcher and two workers, at least
        for f in (run / "episodes").iterdir():                # every admitted record carries its replayed trace
            tr = json.loads((f / "record.json").read_text())["trace"]
            self.assertEqual([(i["block"], i["name"]) for i in tr], [(t, "control") for t in range(3)])
        sys.stderr.write(chr(10) + "[measured, fake study, 3 episodes] " + json.dumps(g, sort_keys=True) + chr(10))
        d = ledger_of(repo)
        self.assertEqual(len(list((d / "seeds").iterdir())), 54)
        sc = self.tmp / "score.json"
        p = subprocess.run(PY + [str(PKG / "scorer.py"), str(run), str(d), str(sc)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, sc.read_text() if sc.exists() else p.stderr)
        tot = json.loads(sc.read_text())["episodes"]
        self.assertEqual(set(tot), {"AA_e0", "AA_e1", "BB_e0"})
        self.assertTrue(all(v["A"] < v["Z"] for v in tot.values()), tot)
        self.assertEqual(json.loads((d / "BOUND.json").read_text())["run_id"], json.loads((run / "RUN.json").read_text())["run_id"])
        # admission fails once a sampler call is missing from the ledger, or an extra one appears
        done = sorted((d / "seeds").glob("*.done"))[0]
        keep = done.read_bytes()
        done.unlink()
        p = subprocess.run(PY + [str(repo / LAUNCHER), "admit", FREEZE, str(run), str(dest)], capture_output=True, text=True, cwd=repo)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("ledger", p.stderr)
        done.write_bytes(keep)
        (d / "seeds" / "999.intent").write_text("{}")
        p = subprocess.run(PY + [str(repo / LAUNCHER), "admit", FREEZE, str(run), str(dest)], capture_output=True, text=True, cwd=repo)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("ledger", p.stderr)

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


class LedgerTests(Base):
    def test_09_second_attempt_refused_whatever_the_folder(self):
        """The FB2 F01 case: a second launch on the same seed inventory, in a new folder or from another worktree."""
        repo, head = build_repo(self.tmp)
        rc, out = launch(repo, self.tmp / "run1", head)
        self.assertEqual(rc, 0, out[-2000:])
        shutil.move(str(self.tmp / "run1"), str(self.tmp / "run1_set_aside"))
        rc, out = launch(repo, self.tmp / "run1", head)
        self.assertNotEqual(rc, 0)
        self.assertIn("already launched", out)
        self.assertFalse((self.tmp / "run1").exists())
        wt = self.tmp / "wt"
        git(repo, "worktree", "add", "-q", "--detach", str(wt), head)
        rc, out = launch(wt, self.tmp / "run2", head)
        self.assertNotEqual(rc, 0)
        self.assertIn("already launched", out)
        self.assertFalse((self.tmp / "run2").exists())

    def _failed(self, job):
        repo, head = build_repo(self.tmp, entry={**ENTRY, "job": job})
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads((run / "CLOSE.json").read_text())["outcome"], "failed")
        return repo, ledger_of(repo), out

    def test_10_seed_drawn_twice(self):
        _, d, out = self._failed("fake_study:job_double")
        self.assertIn("drawn twice", out)

    def test_11_wrong_shape_leaves_spent_seed(self):
        _, d, out = self._failed("fake_study:job_badshape")
        self.assertIn("wrong shape", out)
        names = {p.name for p in (d / "seeds").iterdir()}
        spent = {n[:-7] for n in names if n.endswith(".intent")} - {n[:-5] for n in names if n.endswith(".done")}
        self.assertTrue(spent, "an intent without a done must remain")

    def test_12_unplanned_key_never_reaches_the_sampler(self):
        _, d, out = self._failed("fake_study:job_unplanned")
        self.assertIn("b99:det is not planned", out)
        self.assertFalse(any("b99" in p.read_text() for p in (d / "seeds").glob("*.intent")))

    def test_13_recorded_errors_must_match_the_recount(self):
        """The record claims one error more than the predictions and labels give: never published as succeeded."""
        _, d, out = self._failed("fake_study:job_tamper")
        self.assertIn("independent scorer", out)

    def test_14_every_arm_on_every_evaluation_partition(self):
        _, d, out = self._failed("fake_study:job_skip_arm")
        self.assertIn("arms predicted", out)


class GuardTests(Base):
    def test_15_unguarded_launch_refused_and_spends_nothing(self):
        repo, head = build_repo(self.tmp)
        run = self.tmp / "run"
        rc, out = launch(repo, run, head, cmd="launch")
        self.assertNotEqual(rc, 0)
        self.assertIn("not started by the guard", out)
        self.assertFalse(run.exists())
        self.assertFalse((ledger_of(repo) / "ATTEMPT.json").exists())
        rc, out = launch(repo, run, head)                   # nothing was spent: the guarded start still works
        self.assertEqual(rc, 0, out[-3000:])
        self.assertEqual(guard_record(repo)["state"], "ok")

    def test_16_guard_record_elsewhere_does_not_count(self):
        """A guard started by hand, with the frozen limits but its record outside the attempt's ledger folder."""
        import guard11p1 as G
        import guarded as GD
        repo, head = build_repo(self.tmp)
        run = self.tmp / "run"
        argv = PY + [str(repo / LAUNCHER), "launch", FREEZE, str(run), head]
        r = G.guard(argv, self.tmp / "elsewhere", run, poll=GD.POLL, **LIMITS)
        self.assertEqual(r["state"], "nonzero_exit")
        self.assertIn("no guard record for this attempt", (self.tmp / "elsewhere" / "output.log").read_text(errors="replace"))
        self.assertFalse(run.exists())
        self.assertFalse((ledger_of(repo) / "ATTEMPT.json").exists())

    def test_17_time_limit_mid_run(self):
        """Terminal failure after the first draw: the tree is ended, the attempt stays spent, nothing is admitted."""
        repo, head = build_repo(self.tmp, entry={**ENTRY, "job": "fake_study:job_slow"}, limits={**LIMITS, "seconds": 150})
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        g = guard_record(repo)
        self.assertEqual((g["state"], g["processes_remaining"]), ("time_limit", 0), g)
        d = ledger_of(repo)
        self.assertTrue((d / "ATTEMPT.json").exists())
        self.assertTrue(list((d / "seeds").glob("*.intent")))
        p = admit_cmd(repo, run, self.tmp / "admit.json")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("guard", p.stderr)
        rc, out = launch(repo, self.tmp / "run_again", head)
        self.assertNotEqual(rc, 0)
        self.assertIn("already launched", out)
        self.assertFalse((self.tmp / "run_again").exists())

    def test_18_memory_limit_mid_run(self):
        repo, head = build_repo(self.tmp, entry={**ENTRY, "job": "fake_study:job_hog"})
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        g = guard_record(repo)
        self.assertEqual((g["state"], g["processes_remaining"]), ("memory_limit", 0), g)
        # Windows' peak includes the refused request (16 GiB here), so a failed run's peak is not memory in use.
        self.assertLess(g["peak_job_memory"] - (16 << 30), LIMITS["memory"], g)
        p = admit_cmd(repo, run, self.tmp / "admit.json")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("guard", p.stderr)

    def test_19_limits_must_be_frozen_and_whole(self):
        for name, mutate, msg in (("missing", lambda fz: fz.pop("limits"), "freeze fields"),
                                  ("float", lambda fz: fz["limits"].update(memory=1.5e9), "positive whole numbers"),
                                  ("extra", lambda fz: fz["limits"].update(poll=1), "limits: fields")):
            with self.subTest(name):
                base = self.tmp / name
                base.mkdir()
                repo, head = build_repo(base, mutate=mutate)
                rc, out = launch(repo, base / "run", head)
                self.assertNotEqual(rc, 0)
                self.assertIn(msg, out)
                self.assertFalse((base / "run").exists())
                self.assertFalse((ledger_of(repo) / "guard").exists())


class ReplayTests(Base):
    """Part 5: ordered counts, the decision trace, estimator bounds and replay. Each fault job draws its whole plan."""

    def _refused(self, job, msg):
        repo, head = build_repo(self.tmp, entry={**ENTRY, "job": job})
        run = self.tmp / "run"
        rc, out = launch(repo, run, head)
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads((run / "CLOSE.json").read_text())["outcome"], "failed")
        self.assertIn(msg, out)

    def test_20_decision_using_evaluation_labels_does_not_replay(self):
        self._refused("fake_study:job_peek", "replay differs from the record at item 1")

    def test_21_estimate_outside_its_bounds(self):
        self._refused("fake_study:job_oob", "p_hat = 1.5 is outside its bounds")

    def test_22_non_finite_value_refused_in_the_job(self):
        self._refused("fake_study:job_nan", "g: not finite")

    def test_23_undeclared_decision(self):
        self._refused("fake_study:job_undeclared", "'secret' is not declared")

    def test_24_recorded_decision_not_made(self):
        self._refused("fake_study:job_retrace", "replay differs from the record at item 1")

    def test_25_recorded_counts_must_be_the_archived_rows(self):
        self._refused("fake_study:job_recount", "recorded detector counts differ from the archived rows")


class UnitTests(Base):
    def test_rows_and_scorer(self):
        """Role rules, label withholding, and the scorer catching changed rows, predictions or counts."""
        import io as _io
        import zipfile
        import evidence as EV
        import ledger as L
        import numpy as np
        import scorer as SC
        d = self.tmp / "L"
        L.claim(d, {})
        L.bind(d, "r")
        plan = {"k:det": (1, 4), "k:lab": (2, 3), "k:eval": (3, 5)}
        rows = EV.Rows(L.Draws(d, "r", "J", plan), {"k:det": "detector_only", "k:lab": "calibration", "k:eval": "evaluation"})
        rng = np.random.default_rng(0)
        with self.assertRaises(Exception):
            rows.evaluation("k:det", lambda s, n: (rng.random((n, 3)) < .5, rng.random(n) < .5))
        rows.detectors("k:det", lambda s, n: rng.random((n, 3)) < .5)
        rows.labelled("k:lab", lambda s, n: (rng.random((n, 3)) < .5, rng.random(n) < .5))
        x = rows.evaluation("k:eval", lambda s, n: (rng.random((n, 3)) < .5, rng.random(n) < .5))
        self.assertIsInstance(x, np.ndarray)
        self.assertEqual(x.shape, (5, 3))
        rows.predict("k:eval", "A", x[:, 0])
        with self.assertRaises(Exception):
            rows.predict("k:eval", "A", x[:, 0])
        with self.assertRaises(Exception):
            rows.predict("k:eval", "B", np.zeros(4, bool))
        with self.assertRaises(Exception):
            rows.finish(["A", "B"])
        rows.predict("k:eval", "B", np.zeros(5, bool))
        raw, meta = rows.finish(["A", "B"])
        rec = {"evidence": meta, "draws": rows.draws.done, "seeds": rows.draws.finish()}
        self.assertEqual(set(SC.score_episode(rec, raw, d)), {"A", "B"})
        bad = json.loads(json.dumps(rec))
        bad["evidence"]["errors"]["k:eval"]["A"] += 1
        with self.assertRaises(SC.Mismatch):
            SC.score_episode(bad, raw, d)
        z = np.load(_io.BytesIO(raw))
        for member in ("evaluation_lab/k:eval", "prediction/k:eval/B", "detector_only/k:det", "calibration_lab/k:lab"):
            for bit in (0x80, 0x01):          # a data bit (first row element) and a padding bit
                m = {n: z[n].copy() for n in z.files}
                m[member].reshape(-1)[0] ^= bit
                buf = _io.BytesIO()
                np.savez(buf, **m)
                with self.subTest(member=member, bit=bit), self.assertRaises(SC.Mismatch):
                    SC.score_episode(rec, buf.getvalue(), d)
        buf = _io.BytesIO(raw)
        with zipfile.ZipFile(buf, "a") as zz:
            zz.writestr("extra.npy", zz.read("prediction/k:eval/B.npy"))
        with self.assertRaises(SC.Mismatch):
            SC.score_episode(rec, buf.getvalue(), d)
        # part 5: what a replay may read, and the bounds check
        import replay as RP
        self.assertEqual(meta["counts"]["k:det"]["n"], 4)
        self.assertEqual(set(meta["counts"]), {"k:det", "k:lab"})
        inp = RP.Inputs(rec, raw)
        k, n = inp.counts("k:det")
        self.assertEqual(([int(c) for c in k], n), (meta["counts"]["k:det"]["k"], 4))
        self.assertEqual(inp.labels("k:lab").shape, (3,))
        for bad in (lambda: inp.detectors("k:eval"), lambda: inp.labels("k:eval"), lambda: inp.labels("k:det")):
            with self.assertRaisesRegex(Exception, "replay may not read"):    # refused by role, not by accident
                bad()
        with self.assertRaisesRegex(Exception, "no counts"):
            rows.counts("k:eval")
        dec = {"c": {"v": [0, 1]}}
        RP.check_trace([{"block": 0, "name": "c", "output": {"v": 0.5}}], dec)
        for tr in ([{"block": 0, "name": "c", "output": {"v": 2}}], [{"block": 0, "name": "c", "output": {"v": True}}],
                   [{"block": 0, "name": "c", "output": {}}], [{"block": 0, "name": "d", "output": {"v": 0}}], [],
                   [{"block": 1, "name": "c", "output": {"v": 0}}, {"block": 0, "name": "c", "output": {"v": 0}}]):
            with self.subTest(trace=tr), self.assertRaises(Exception):
                RP.check_trace(tr, dec)
        for spec in ({"decisions": {}}, {"decisions": {"c": {"v": [1, 0]}}}, {"decisions": {"c": {"v": [0, float("inf")]}}}, {}):
            with self.subTest(spec=spec), self.assertRaises(Exception):
                RP.check_decisions(spec)

    def test_guard_imitations(self):
        """A guard record in the right place with the frozen limits is not enough: the parent must be the guard that
        wrote it, and Windows must report the guard's job around this process."""
        import guard11p1 as G
        import guarded as GD
        d = self.tmp / "L"
        GD.record_dir(d).mkdir(parents=True)
        start = {"schema": G.SCHEMA, "limits": {**LIMITS, "poll": GD.POLL}}
        f = GD.record_dir(d) / "START.json"
        f.write_text(json.dumps({**start, "guard_pid": os.getppid() + 1}))
        with self.assertRaisesRegex(Exception, "parent process"):
            GD.inside_guard(d, LIMITS)
        f.write_text(json.dumps({**start, "guard_pid": os.getppid()}))     # the right parent, but no guard job
        with self.assertRaisesRegex(Exception, "not in a job object|the job's limits differ"):
            GD.inside_guard(d, LIMITS)
        f.write_text(json.dumps({**start, "limits": {**LIMITS, "memory": 1, "poll": GD.POLL}, "guard_pid": os.getppid()}))
        with self.assertRaisesRegex(Exception, "limits differ from the freeze"):
            GD.inside_guard(d, LIMITS)

    def test_ledger_claim_and_draws(self):
        import ledger as L
        import numpy as np
        d = self.tmp / "L"
        L.claim(d, {"x": 1})
        with self.assertRaises(L.AttemptRefused):
            L.claim(d, {"x": 2})
        L.bind(d, "r1")
        with self.assertRaises(FileExistsError):
            L.bind(d, "r2")
        with self.assertRaises(Exception):
            L.Draws(d, "other", "J", {"k": (5, 3)})
        dr = L.Draws(d, "r1", "J", {"k": (5, 3), "m": (6, 2)})
        dr.draw("k", lambda s, r: np.zeros((r, 4)))
        with self.assertRaises(Exception):
            dr.finish()
        dr.draw("m", lambda s, r: (np.zeros(r), np.ones(r)))
        self.assertEqual(dr.finish(), {"k": 5, "m": 6})
        self.assertEqual(set(L.check(d, "r1", {"J": {"k": (5, 3), "m": (6, 2)}})["J"]), {"k", "m"})
        with self.assertRaises(Exception):
            L.check(d, "r1", {"J": {"k": (5, 3), "m": (6, 2), "n": (7, 1)}})
        dr2 = L.Draws(d, "r1", "J2", {"k": (5, 3)})
        with self.assertRaises(L.AttemptRefused):
            dr2.draw("k", lambda s, r: np.zeros(r))
        with self.assertRaises(Exception):
            L.Draws(d, "r1", "J3", {"a": (8, 1), "b": (8, 1)})

    def test_launch_takes_no_callables(self):
        import ledger  # noqa: F401  (importable outside a run)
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
