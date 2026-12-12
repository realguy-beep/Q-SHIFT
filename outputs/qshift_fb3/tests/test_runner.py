"""P3 runner tests (from P2; adds the attacks of Codex's P2 review): real processes, a real git repository, the real guard; numpy draws in place of Stim.

Each integration test builds a temporary repository holding copies of the lifecycle, strict, runkit, envcheck, the P2
runner and a fake study, commits it, commits a freeze directly above it, and starts it with `launch_p2.py run`."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
OUT = PKG.parent
sys.path[:0] = [str(PKG), str(OUT / "qshift_p1_launcher"), str(OUT / "qshift_v11_p0_hotfix"),
                str(OUT / "qshift_decoder_bank_v11"), str(OUT / "qshift_decoder_bank_v8")]
import numpy as np  # noqa: E402

COPY = {"outputs/qshift_v11_p0_hotfix/lifecycle11p0.py": OUT / "qshift_v11_p0_hotfix/lifecycle11p0.py",
        "outputs/qshift_decoder_bank_v11/strict.py": OUT / "qshift_decoder_bank_v11/strict.py",
        "outputs/qshift_decoder_bank_v8/runkit.py": OUT / "qshift_decoder_bank_v8/runkit.py",
        "outputs/qshift_p1_launcher/envcheck.py": OUT / "qshift_p1_launcher/envcheck.py",
        **{f"outputs/qshift_fb3/{n}": PKG / n for n in ("guard_p2.py", "guarded2.py", "ledger2.py", "broker.py",
                                                              "scorer2.py", "study_p2.py", "launch_p2.py",
                                                              "step_child.py")},
        "outputs/qshift_fb3/tests/fake_study2.py": PKG / "tests/fake_study2.py"}
ROOTS = ["outputs/qshift_fb3", "outputs/qshift_fb3/tests", "outputs/qshift_p1_launcher",
         "outputs/qshift_v11_p0_hotfix", "outputs/qshift_decoder_bank_v11", "outputs/qshift_decoder_bank_v8"]
T = "outputs/qshift_fb3/tests/"
FREEZE = T + "FAKE_FREEZE.json"
F = "fake_study2:"
ENTRY = {k: F + k for k in ("plan", "sampler", "step", "decode", "preflight", "seed_keys", "episodes", "admit")}
PY = [sys.executable, "-B", "-E", "-s"]
LAUNCHER = "outputs/qshift_fb3/launch_p2.py"
MB = 1 << 20
LIMITS = {"seconds": 1200, "memory": 6144 * MB, "disk": 200 * MB, "free": 1024 * MB}
REPLAY = {"lags": {"detector_only": 0, "calibration": 1},
          "fields": {"g": ["num", 0, 1000000], "change": ["bool"], "p_hat": ["num", 0.0, 1.0], "agree": ["num", 0.0, 1.0],
                     "key": ["str"]}}
KEYS = [f"fake:{s}:e{e}:b{t}:{p}" for s, n in {"AA": 2, "BB": 1}.items() for e in range(n) for t in range(3)
        for p in ("det", "lab", "eval")]


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def _freeze(repo, entry, fixed, limits, mutate):
    head = git(repo, "rev-parse", "HEAD")
    files = sorted(set(COPY) | {T + n for n in ("fake_seeds.json", "fake_reserved.json", "fake_training.json")})
    spec = dict(training=T + "fake_training.json", seeds=T + "fake_seeds.json", reserved_seeds=[T + "fake_reserved.json"],
                episodes={"AA": 2, "BB": 1}, workers=2, entry=entry, import_roots=ROOTS, fixed_keys=list(fixed),
                limits=limits, arms=["A", "Z"], replay=REPLAY)
    code = ("import sys, json; sys.path[:0] = [r'%s/' + r for r in %r]; import study_p2 as S; "
            "sys.stdout.buffer.write(S.make_freeze(r'%s', %r, %r, imports=['fake_study2'], **json.loads(sys.argv[1])))"
            % (repo.as_posix(), ROOTS, repo.as_posix(), head, files))
    raw = subprocess.run(PY + ["-c", code, json.dumps(spec)], capture_output=True, check=True, cwd=repo).stdout
    if mutate:
        fz = json.loads(raw)
        mutate(fz)
        raw = (json.dumps(fz, indent=1, sort_keys=True) + chr(10)).encode()
    (repo / FREEZE).write_bytes(raw)
    git(repo, "add", FREEZE)
    git(repo, "commit", "-q", "-m", "freeze")
    return git(repo, "rev-parse", "HEAD")


def build_repo(base, entry=None, fixed=("bank:A", "bank:B"), limits=None, mutate=None):
    repo = base / "repo"
    for rel, src in COPY.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(src.read_bytes())
    (repo / T / "fake_seeds.json").write_text(json.dumps(
        {"seeds": {k: 1000 + i for i, k in enumerate(KEYS)}, "screened": {T + "fake_reserved.json": {"values": 2}}}))
    (repo / T / "fake_reserved.json").write_text(json.dumps({"seeds": {"x": 11, "y": 12}}))
    (repo / T / "fake_training.json").write_text(json.dumps({"t": 1}))
    (repo / ".gitattributes").write_text("* -text\n")
    git(repo.parent, "init", "-q", str(repo))
    for k, v in (("user.name", "test"), ("user.email", "test@example.invalid"), ("core.autocrlf", "false")):
        git(repo, "config", k, v)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "code")
    return repo, _freeze(repo, {**ENTRY, **(entry or {})}, fixed, limits or LIMITS, mutate)


def new_inventory(repo, seeds):
    """A second code commit with another seed book, and its freeze."""
    (repo / T / "fake_seeds.json").write_text(json.dumps(
        {"seeds": seeds, "screened": {T + "fake_reserved.json": {"values": 2}}}))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "new seed book")
    return _freeze(repo, ENTRY, ("bank:A", "bank:B"), LIMITS, None)


def ledger_of(repo):
    import ledger2 as L
    fz = json.loads((repo / FREEZE).read_text())
    return L.ledger_dir(repo, fz["files"][fz["seeds"]])


def logs(repo):
    d = ledger_of(repo)
    out = ""
    for f in sorted(d.glob("guard/output.log")) + sorted(d.glob("admit/*/output.log")):
        out += f.read_text(errors="replace")
    return out


def cli(repo, *args, py=PY):
    p = subprocess.run(py + [str(repo / LAUNCHER), args[0], FREEZE, *map(str, args[1:])], capture_output=True, text=True,
                       cwd=repo, timeout=1800)
    return p.returncode, p.stdout + p.stderr + logs(repo)


def guard_record(repo):
    return json.loads((ledger_of(repo) / "guard" / "GUARD.json").read_text())


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p3r_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def refused_before_claim(self, repo, run, out, msg):
        self.assertIn(msg, out)
        self.assertFalse(run.exists())
        self.assertFalse((ledger_of(repo) / "ATTEMPT.json").exists())
        sp = ledger_of(repo).parent / "spent"
        self.assertFalse(sp.exists() and any(sp.iterdir()))

    def failed_run(self, entry, msg):
        repo, head = build_repo(self.tmp, entry=entry)
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads((run / "CLOSE.json").read_text())["outcome"], "failed")
        self.assertIn(msg, out)
        return repo, run, out


class RunTests(Base):
    def test_01_success_admission_and_scores(self):
        repo, head = build_repo(self.tmp)
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertEqual(rc, 0, out[-3000:])
        g = guard_record(repo)
        self.assertEqual((g["state"], g["bound"]["outcome"]), ("ok", "succeeded"))
        self.assertEqual(g["bound"]["run_id"], json.loads((run / "RUN.json").read_text())["run_id"])
        dest = self.tmp / "admit.json"
        rc, out = cli(repo, "admit", run, dest)
        self.assertEqual(rc, 0, out[-3000:])
        adm = json.loads(dest.read_text())
        self.assertEqual(set(adm["scores"]), {"AA_e0", "AA_e1", "BB_e0"})
        self.assertTrue(all(v["totals"]["A"] < v["totals"]["Z"] for v in adm["scores"].values()), adm["scores"])
        self.assertEqual(adm["result"], {a: sum(v["totals"][a] for v in adm["scores"].values()) for a in "AZ"})
        for v in adm["scores"].values():                         # FB3: per-partition counts add up to the totals
            self.assertEqual({a: sum(p[a] for p in v["partitions"].values()) for a in "AZ"}, v["totals"])
        d = ledger_of(repo)
        self.assertEqual(len(list((d.parent / "spent").iterdir())), 27)
        self.assertEqual(len(list((d / "seeds").iterdir())), 54)
        for ep in (run / "episodes").iterdir():                      # no evaluation label is in any archive
            names = zipfile.ZipFile(ep / "archive.npz").namelist()
            self.assertFalse([n for n in names if n.startswith("evaluation_lab")])
            self.assertEqual(len([n for n in names if n.startswith("prediction/")]), 6)
            rec = json.loads((ep / "record.json").read_text())
            self.assertEqual([i["block"] for i in rec["trace"]], [0, 1, 2])
            self.assertNotIn("errors", json.dumps(rec))
        sc = self.tmp / "score.json"
        p = subprocess.run(PY + [str(PKG / "scorer2.py"), str(run), str(d), str(sc)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, sc.read_text() if sc.exists() else p.stderr)
        self.assertEqual(json.loads(sc.read_text())["episodes"], adm["scores"])
        sys.stderr.write(chr(10) + "[measured, fake study] " + json.dumps(adm["guard"], sort_keys=True) + chr(10))
        # a guard record bound to another run is refused
        gpath = d / "guard" / "GUARD.json"
        keep = gpath.read_bytes()
        bpath = d / "guard" / "BIND.json"
        bkeep = bpath.read_bytes()
        other = {**g["bound"], "run_id": "someone-else"}                # GUARD.json and BIND.json edited together
        gpath.write_text(json.dumps({**g, "bound": other}))
        bpath.write_text(json.dumps(other))
        rc, out = cli(repo, "admit", run, self.tmp / "admit2.json")
        self.assertNotEqual(rc, 0)
        self.assertIn("bound to another run", out)
        gpath.write_bytes(keep)
        bpath.write_bytes(bkeep)
        # BIND.json must agree with the record's binding
        bpath.write_text(json.dumps({**json.loads(bkeep), "close_sha256": "0" * 64}))
        rc, out = cli(repo, "admit", run, self.tmp / "admit3.json")
        self.assertNotEqual(rc, 0)
        self.assertIn("BIND.json differs", out)
        bpath.write_bytes(bkeep)
        self.assertTrue((d / "guard" / "tmp").is_dir())                 # the child's TEMP is inside the guard record
        self.assertTrue((d / "admit" / "1" / "OUTPUT.json").is_file())  # admission output inside its record
        for ep in (run / "episodes").iterdir():
            man = json.loads((ep / "record.json").read_text())["evidence"]["manifest"]
            self.assertEqual(set(man), {"plan_sha256", "labels_sha256", "predictions_sha256", "calls_sha256"})

    def test_02_inner_commands_refuse_without_the_guard(self):
        """Codex P2 P1-05: the direct inner commands refuse before any study code is imported or called."""
        repo, head = build_repo(self.tmp, entry={"plan": F + "plan_marker"})
        mark = repo / T / "PLAN_CALLED"
        run = self.tmp / "run"
        rc, out = cli(repo, "launch", run, head)
        self.assertNotEqual(rc, 0)
        self.refused_before_claim(repo, run, out, "not started by the guard")
        self.assertFalse(mark.exists(), "study code ran before the guard check")
        rec = ledger_of(repo) / "admit" / "1"
        rc, out = cli(repo, "admit-inner", run, rec)
        self.assertNotEqual(rc, 0)
        self.assertIn("not started by the guard", out)
        self.assertFalse(mark.exists(), "study code ran before the guard check")

    def test_03_preflight_inside_the_guard_spends_the_attempt(self):
        """Every piece of study code runs inside the guard, so a failed preflight ends the attempt (no draw is made)."""
        repo, head = build_repo(self.tmp, fixed=("bank:A", "bank:BROKEN"))
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertNotEqual(rc, 0)
        self.refused_before_claim(repo, run, out, "bank:BROKEN: decoder did not build")
        self.assertTrue((ledger_of(repo) / "guard" / "GUARD.json").exists())
        rc, out = cli(repo, "run", self.tmp / "run2", head)
        self.assertIn("already launched", out)

    def test_04_time_limit_mid_run(self):
        repo, head = build_repo(self.tmp, entry={"sampler": F + "sampler_slow"}, limits={**LIMITS, "seconds": 150})
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertNotEqual(rc, 0)
        g = guard_record(repo)
        self.assertEqual((g["state"], g["processes_remaining"], g["bound"]), ("time_limit", 0, None), g)
        rc, out = cli(repo, "admit", run, self.tmp / "a.json")
        self.assertNotEqual(rc, 0)
        self.assertIn("guard", out)


class DrawTests(Base):
    def test_05_plan_must_use_the_book_exactly_once(self):
        for name, msg in (("plan_unknown_key", "is not in the book"), ("plan_duplicate", "planned twice"),
                          ("plan_missing", "book keys not planned"), ("plan_flaky", "plan function is not deterministic"),
                          ("plan_eval_first", "comes before its other partitions")):
            with self.subTest(name):
                base = self.tmp / name
                base.mkdir()
                repo, head = build_repo(base, entry={"plan": F + name})
                run = base / "run"
                rc, out = cli(repo, "run", run, head)
                self.assertNotEqual(rc, 0)
                self.refused_before_claim(repo, run, out, msg)

    def test_06_wrong_width_is_refused_after_the_seed_is_spent(self):
        repo, run, out = self.failed_run({"sampler": F + "sampler_badcols"}, "not (64, 8)")
        d = ledger_of(repo)
        names = {p.name for p in (d / "seeds").iterdir()}
        spent = {n[:-7] for n in names if n.endswith(".intent")} - {n[:-5] for n in names if n.endswith(".done")}
        self.assertTrue(spent and all((d.parent / "spent" / s).exists() for s in spent))

    def test_07_seed_spent_by_another_inventory(self):
        """Codex P1-03: a second book that shares one seed with a book already drawn is refused before its claim."""
        repo, head = build_repo(self.tmp)
        rc, out = cli(repo, "run", self.tmp / "run1", head)
        self.assertEqual(rc, 0, out[-2000:])
        seeds = {k: 5000 + i for i, k in enumerate(KEYS)}
        seeds[KEYS[5]] = 1000                                         # the first book's first seed
        head2 = new_inventory(repo, seeds)
        run2 = self.tmp / "run2"
        rc, out = cli(repo, "run", run2, head2)
        self.assertNotEqual(rc, 0)
        self.assertIn("seeds already spent in this repository: ['1000']", out)
        self.assertFalse(run2.exists())
        self.assertFalse((ledger_of(repo) / "ATTEMPT.json").exists())


class BoundPlanTests(Base):
    def test_14_broker_draws_only_the_bound_plan(self):
        """Codex P2 P1-01: a plan that assigns seeds differently in a broker process changes nothing: the broker
        never calls the plan function; every spent seed matches the plan bound to the attempt."""
        import ledger2 as L
        repo, head = build_repo(self.tmp, entry={"plan": F + "plan_per_process"})
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertEqual(rc, 0, out[-3000:])
        d = ledger_of(repo)
        plans, _ = L.bound_plans(d)
        want = {str(e["seed"]): (job, e["key"]) for job, p in plans.items() for e in p}
        for f in (d.parent / "spent").iterdir():
            got = json.loads(f.read_text())
            self.assertEqual((got["job"], got["key"]), want[f.name])
        self.assertEqual(sorted(p.name for p in (d / "brokers").iterdir()), ["AA_e0", "AA_e1", "BB_e0"])
        rc, out = cli(repo, "admit", run, self.tmp / "a.json")
        self.assertEqual(rc, 0, out[-3000:])

    def test_15_each_decoder_gets_pristine_rows(self):
        """Codex P2 P1-09: a decoder that edits its input in place cannot change what the next arm sees."""
        repo, head = build_repo(self.tmp, entry={"decode": F + "decode_inplace"})
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertEqual(rc, 0, out[-3000:])
        for ep in (run / "episodes").iterdir():
            z = np.load(ep / "archive.npz")
            for n in z.files:
                if n.startswith("prediction/"):
                    _, k, arm = n.split("/")
                    det = np.unpackbits(z[f"evaluation_det/{k}"], axis=-1, count=8).astype(bool)
                    pred = np.unpackbits(z[n], count=len(det)).astype(bool)
                    self.assertTrue(np.array_equal(pred, det[:, 0]), (ep.name, n))
        rc, out = cli(repo, "admit", run, self.tmp / "a.json")
        self.assertEqual(rc, 0, out[-3000:])


class ControllerTests(Base):
    def test_08_current_block_calibration_is_not_visible(self):
        self.failed_run({"step": F + "step_future"}, "(block 0, calibration) is not visible yet")

    def test_09_evaluation_partitions_are_not_available(self):
        self.failed_run({"step": F + "step_eval"}, "b00:eval is not available to the controller")

    def test_10_every_arm_on_every_scored_block(self):
        self.failed_run({"step": F + "step_no_arm"}, "trace b0: actions ['A']")

    def test_11_trace_bounds(self):
        self.failed_run({"step": F + "step_oob"}, "p_hat = 1.5 is outside its bounds")

    def test_12_decision_from_a_hidden_input_does_not_replay(self):
        self.failed_run({"step": F + "step_hidden"}, "replay differs from the record")

    def test_17_reference_arm_beside_the_controllers(self):
        """FB3: arm Z comes from the optional reference entry, the controller returns only A; the run and admission
        succeed, and every scored block's Z is the reference's key."""
        repo, head = build_repo(self.tmp, entry={"step": F + "step_a_only", "reference": F + "reference"})
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertEqual(rc, 0, out[-3000:])
        rc, out = cli(repo, "admit", run, self.tmp / "admit.json")
        self.assertEqual(rc, 0, out[-3000:])
        for ep in (run / "episodes").iterdir():
            rec = json.loads((ep / "record.json").read_text())
            self.assertEqual({i["actions"]["Z"] for i in rec["trace"]}, {"zero"})

    def test_18_reference_may_not_overlap_the_controller(self):
        self.failed_run({"reference": F + "reference_overlap"}, "the reference arms overlap the controller's")

    def test_19_module_imported_mid_episode_is_origin_checked(self):
        """FB3: the step process re-runs the origin check when it closes, so a module the step imports after its first
        check (as the controller's estimators are) is checked too. Here it is not frozen: the run fails."""
        repo, head = build_repo(self.tmp, entry={"step": F + "step_lazy"})
        (repo / T / "fb3_lazy_extra.py").write_text("X = 1" + chr(10))             # untracked, on a declared import root
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads((run / "CLOSE.json").read_text())["outcome"], "failed")
        self.assertIn("module is not frozen: " + T + "fb3_lazy_extra.py", out)

    def test_16_step_cannot_reach_the_runners_rows(self):
        """FB3 (P3's declared limit): a step that walks the call stack for the current block's calibration rows (the
        runner holds them; lag 1 hides them) finds them when called in the runner's process, and finds nothing in the
        guarded run, where the step runs in its own process."""
        import study_p2 as S
        import fake_study2 as FS
        trace, _ = UnitTests._loop(self, UnitTests._rows(5), FS.step_frame_loop, lambda c, k, d: d[:, 0].copy())
        self.assertTrue(any(i["output"]["h"] == "found" for i in trace))          # in-process: reachable
        repo, head = build_repo(self.tmp, entry={"step": F + "step_frame"})
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertEqual(rc, 0, out[-3000:])
        for ep in (run / "episodes").iterdir():
            rec = json.loads((ep / "record.json").read_text())
            self.assertEqual([i["output"]["key"] == "found" for i in rec["trace"]], [False] * len(rec["trace"]))
        self.assertTrue(hasattr(S, "IsolatedStep"))

    def test_13_prediction_must_replay_with_the_frozen_decoder(self):
        """FB3: the run's close re-decodes nothing, so an unstable decoder passes it; admission's full replay, which
        runs before any score, refuses it and writes no output."""
        repo, head = build_repo(self.tmp, entry={"decode": F + "decode_unstable"})
        run = self.tmp / "run"
        rc, out = cli(repo, "run", run, head)
        self.assertEqual(rc, 0, out[-3000:])
        rc, out = cli(repo, "admit", run, self.tmp / "a.json")
        self.assertNotEqual(rc, 0)
        self.assertIn("differs from the frozen decoder on the recorded key and rows", out)
        self.assertFalse((self.tmp / "a.json").exists())


class UnitTests(Base):
    def _broker(self, plan, arms=("A", "Z")):
        import broker as BR
        import ledger2 as L
        d = self.tmp / "L" / ("0" * 64)
        L.claim(d, {}, [e["seed"] for e in plan], b"{}")
        L.bind(d, "r")
        L.broker_started(d, "r", "J")

        def sampler(ctx, job, e):
            rng = np.random.default_rng(e["seed"])
            det = rng.random((e["rows"], e["cols"])) < 0.3
            return det if e["role"] == "detector_only" else (det, rng.random(e["rows"]) < 0.5)
        b = BR.Broker(d, "r", "J", plan, sampler, list(arms), {})
        b.plan_sha256 = "0" * 64
        return b, d

    def test_broker_protocol(self):
        self._protocol()

    def _protocol(self):
        from strict import Invalid
        plan = [{"key": "a", "block": 0, "role": "detector_only", "rows": 5, "cols": 3, "seed": 1, "seed_key": "s1"},
                {"key": "b", "block": 0, "role": "calibration", "rows": 4, "cols": 3, "seed": 2, "seed_key": "s2"},
                {"key": "c", "block": 0, "role": "evaluation", "rows": 6, "cols": 3, "seed": 3, "seed_key": "s3"}]
        b, d = self._broker(plan)
        with self.assertRaisesRegex(Invalid, "out of the frozen order"):
            b.draw("b")
        self.assertEqual(len(b.draw("a")), 1)
        self.assertEqual(len(b.draw("b")), 2)
        with self.assertRaisesRegex(Invalid, "not a drawn evaluation partition"):
            b.predict("c", "A", np.zeros(6, bool))
        got = b.draw("c")
        self.assertEqual(len(got), 1)                                # detector rows only: never the labels
        self.assertEqual(got[0].shape, (6, 3))
        b.predict("c", "A", got[0][:, 0])
        with self.assertRaisesRegex(Invalid, "predicted twice"):
            b.predict("c", "A", got[0][:, 0])
        with self.assertRaisesRegex(Invalid, "is not declared"):
            b.predict("c", "Q", got[0][:, 0])
        with self.assertRaisesRegex(Invalid, "prediction shape"):
            b.predict("c", "Z", np.zeros(5, bool))
        with self.assertRaisesRegex(Invalid, "arms predicted"):
            b.finish()
        b.predict("c", "Z", np.zeros(6, bool))
        with self.assertRaisesRegex(Invalid, "beyond the frozen plan"):
            b.draw("d")
        raw, meta, seeds = b.finish()
        self.assertNotIn("evaluation_lab/c.npy", zipfile.ZipFile(io.BytesIO(raw)).namelist())
        self.assertTrue((d / "labels" / "J.npz").exists())
        self.assertEqual(seeds, {"a": 1, "b": 2, "c": 3})
        self.assertNotIn("errors", json.dumps(meta))
        return raw, meta, d

    def test_scorer_catches_equal_count_and_archive_edits(self):
        import ledger2 as L
        import scorer2 as SC
        raw, meta, d = self._protocol()
        rec = {"evidence": meta, "seeds": {"a": 1, "b": 2, "c": 3}}
        calls = L.check(d, "r", {"J": [{"key": k, "seed": s, "rows": r} for k, s, r in (("a", 1, 5), ("b", 2, 4), ("c", 3, 6))]})["J"]
        tot = SC.score_episode(rec, raw, d, "J", calls)
        self.assertEqual(set(tot["totals"]), {"A", "Z"})
        self.assertEqual(tot["partitions"], {"c": tot["totals"]})       # FB3: one evaluation partition here
        z = np.load(io.BytesIO(raw))
        m = {n: z[n].copy() for n in z.files}
        lab = np.unpackbits(np.load(d / "labels" / "J.npz")["c"], count=6).astype(bool)
        # a prediction that keeps the error count: set row i to its label and row j to the opposite of its label
        p = np.unpackbits(m["prediction/c/Z"], count=6).astype(bool)
        wrong, right = np.flatnonzero(p != lab), np.flatnonzero(p == lab)
        self.assertTrue(len(wrong) and len(right), "fixture needs one right and one wrong row")
        q = p.copy()
        q[wrong[0]], q[right[0]] = lab[wrong[0]], not lab[right[0]]
        self.assertEqual(int((q != lab).sum()), int((p != lab).sum()))
        buf = io.BytesIO()
        np.savez(buf, **{**m, "prediction/c/Z": np.packbits(q)})
        with self.assertRaisesRegex(SC.Mismatch, "differs from the one the broker received"):
            SC.score_episode(rec, buf.getvalue(), d, "J", calls)
        for member, bit in (("detector_only/a", 0x80), ("calibration_lab/b", 0x01), ("evaluation_det/c", 0x80)):
            mm = {n: z[n].copy() for n in z.files}
            mm[member].reshape(-1)[0] ^= bit
            buf = io.BytesIO()
            np.savez(buf, **mm)
            with self.subTest(member), self.assertRaises(SC.Mismatch):
                SC.score_episode(rec, buf.getvalue(), d, "J", calls)
        buf = io.BytesIO(raw)
        with zipfile.ZipFile(buf, "a") as zz:
            zz.writestr("detector_only/a.npy", zz.read("detector_only/a.npy"))
        with self.assertRaisesRegex(SC.Mismatch, "duplicate archive member"):
            SC.score_episode(rec, buf.getvalue(), d, "J", calls)
        # P3 manifest: coordinated edits of a ledger file are caught by the committed record's manifest
        lpath = d / "labels" / "J.npz"
        keep = lpath.read_bytes()
        lb = io.BytesIO()
        np.savez(lb, c=np.packbits(~lab))
        lpath.write_bytes(lb.getvalue())
        with self.assertRaisesRegex(SC.Mismatch, "label file differs from the manifest"):
            SC.score_episode(rec, raw, d, "J", calls)
        lpath.write_bytes(keep)
        ppath = d / "predictions" / "J.json"
        keep = ppath.read_bytes()
        ppath.write_text(json.dumps({**json.loads(keep), "c": {"A": "0" * 64, "Z": "0" * 64}}))
        with self.assertRaisesRegex(SC.Mismatch, "prediction digests differ from the manifest"):
            SC.check_episode(rec, raw, d, "J", calls)
        ppath.write_bytes(keep)
        dpath = d / "seeds" / "3.done"
        keep = dpath.read_bytes()
        dpath.write_bytes(keep.replace(b"sha256", b"sha256 "))
        with self.assertRaisesRegex(SC.Mismatch, "ledger's records differ from the manifest"):
            SC.check_episode(rec, raw, d, "J", calls)
        dpath.write_bytes(keep)
        SC.score_episode(rec, raw, d, "J", calls)

    def test_view_visibility(self):
        import study_p2 as S
        from strict import Invalid
        store = {"d0": (0, "detector_only", np.zeros((2, 3), bool), None), "c0": (0, "calibration", np.zeros((2, 3), bool),
                 np.ones(2, bool)), "c1": (1, "calibration", np.zeros((2, 3), bool), np.ones(2, bool))}
        lags = {"detector_only": 0, "calibration": 1, "evaluation": 0}
        index = {"d0": (0, "detector_only"), "c0": (0, "calibration"), "c1": (1, "calibration"), "e0": (1, "evaluation")}
        v = S.View(S.visible(store, 1, lags), 1, index)
        self.assertEqual(v.keys(), ["c0", "d0"])
        self.assertEqual(set(v._p), {"c0", "d0"})                       # no rows of hidden partitions in the view
        self.assertFalse(v._p["c0"][1].flags.writeable)
        self.assertEqual(v.labels("c0").tolist(), [True, True])
        for bad, msg in ((lambda: v.labels("c1"), "not visible yet"), (lambda: v.labels("d0"), "has no labels"),
                         (lambda: v.detectors("e0"), "not available")):
            with self.assertRaisesRegex(Invalid, msg):
                bad()

    def _loop(self, rows, step, decode):
        import study_p2 as S
        plan = [{"key": f"b{t}:{p}", "block": t, "role": r, "rows": 4, "cols": 3}
                for t in range(3) for p, r in (("det", "detector_only"), ("lab", "calibration"), ("eval", "evaluation"))]
        ctx = {"replay": {"lags": {"detector_only": 0, "calibration": 1}, "fields": {"h": ["str"]}}, "arms": ["A", "Z"]}
        preds = {}
        trace = S.run_steps(ctx, "J", plan, step, decode, lambda e: rows[e["key"]],
                            lambda k, a, p: preds.__setitem__((k, a), p))
        return trace, preds

    @staticmethod
    def _rows(seed):
        rng = np.random.default_rng(seed)
        out = {}
        for t in range(3):
            out[f"b{t}:det"] = (rng.random((4, 3)) < 0.5, None)
            out[f"b{t}:lab"] = (rng.random((4, 3)) < 0.5, rng.random(4) < 0.5)
            out[f"b{t}:eval"] = (rng.random((4, 3)) < 0.5, None)
        return out

    def test_step_sees_nothing_outside_its_lags(self):
        """Codex P2 P1-07: a step that hashes everything reachable from its view. Changing any partition that is not
        visible at t (current or later calibration, any evaluation rows, later blocks) leaves decisions 0..t equal."""
        import hashlib

        def everything(x, h, seen):
            if id(x) in seen:
                return
            seen.add(id(x))
            if isinstance(x, np.ndarray):
                h.update(x.tobytes())
            elif isinstance(x, dict):
                for k in sorted(x, key=str):
                    h.update(str(k).encode())
                    everything(x[k], h, seen)
            elif isinstance(x, (list, tuple)):
                for y in x:
                    everything(y, h, seen)
            elif hasattr(x, "__dict__"):
                everything(vars(x), h, seen)

        def step(ctx, job, t, state, view):
            h = hashlib.sha256()
            everything(view, h, set())
            return None, {"A": "k", "Z": "k"}, {"h": h.hexdigest()}

        def decode(ctx, key, det):
            return det[:, 0].copy()
        base = self._rows(1)
        ref, _ = self._loop(base, step, decode)
        for t in range(3):
            changed = dict(base)
            for k, (det, lab) in base.items():
                u, part = int(k[1]), k.split(":")[1]
                hidden = u > t or part == "eval" or (part == "lab" and u > t - 1)
                if hidden:
                    changed[k] = (~det, None if lab is None else ~lab)
            got, _ = self._loop(changed, step, decode)
            with self.subTest(t=t):
                self.assertEqual(got[:t + 1], ref[:t + 1])

    def test_each_decoder_call_gets_pristine_rows(self):
        seen = []

        def step(ctx, job, t, state, view):
            return None, {"A": "k", "Z": "k"}, {"h": "x"}

        def decode(ctx, key, det):
            seen.append(det.copy())
            det ^= True
            return det[:, 0]
        rows = self._rows(2)
        _, preds = self._loop(rows, step, decode)
        self.assertEqual(len(seen), 6)
        for i in range(0, 6, 2):
            self.assertTrue(np.array_equal(seen[i], seen[i + 1]))
            self.assertTrue(np.array_equal(seen[i], rows[f"b{i // 2}:eval"][0]))
        for (k, a), p in preds.items():
            self.assertTrue(np.array_equal(p, ~rows[k][0][:, 0]))          # its own edit, not the other arm's

    def test_replay_modes(self):
        """FB3: decode=False replays every step on the archived predictions (strict on their number); decode=True also
        re-decodes and catches an edited prediction. A step change is caught either way."""
        from unittest import mock

        import study_p2 as S
        from strict import Invalid

        def step(ctx, job, t, state, view):
            x = view.detectors(f"b{t}:det")
            return None, {"A": "x0", "Z": "zero"}, {"h": str(int(x.sum()))}

        def decode(ctx, key, det):
            return det[:, 0].copy() if key == "x0" else np.zeros(len(det), bool)
        rows = self._rows(4)
        trace, preds = self._loop(rows, step, decode)
        plan = [{"key": f"b{t}:{p}", "block": t, "role": r, "rows": 4, "cols": 3}
                for t in range(3) for p, r in (("det", "detector_only"), ("lab", "calibration"), ("eval", "evaluation"))]
        part = {"detector_only": "detector_only", "calibration": "calibration_det", "evaluation": "evaluation_det"}
        members = {f"{part[e['role']]}/{e['key']}": np.packbits(rows[e["key"]][0], axis=-1) for e in plan}
        members.update({f"calibration_lab/{e['key']}": np.packbits(rows[e["key"]][1]) for e in plan if e["role"] == "calibration"})
        members.update({f"prediction/{k}/{a}": np.packbits(p) for (k, a), p in preds.items()})
        ctx = {"replay": {"lags": {"detector_only": 0, "calibration": 1}, "fields": {"h": ["str"]}}, "arms": ["A", "Z"]}
        rec = {"trace": json.loads(json.dumps(trace))}
        ctx["entry"] = {}
        with mock.patch.object(S, "resolve", lambda c, role: {"decode": decode}[role]):
            for dec in (False, True):
                S.replay_episode(ctx, plan, "J", rec, members, decode=dec, step_fn=step)
            edited = {**members, "prediction/b1:eval/A": np.packbits(~preds[("b1:eval", "A")])}
            S.replay_episode(ctx, plan, "J", rec, edited, decode=False, step_fn=step)        # the close leaves this to admission
            with self.assertRaisesRegex(Invalid, "differs from the frozen decoder"):
                S.replay_episode(ctx, plan, "J", rec, edited, decode=True, step_fn=step)
            changed = {**rec, "trace": [dict(i, output={"h": "0"}) for i in rec["trace"]]}
            for dec in (False, True):
                with self.assertRaisesRegex(Invalid, "replay differs from the record"):
                    S.replay_episode(ctx, plan, "J", changed, members, decode=dec, step_fn=step)
            short = {k: v for k, v in members.items() if k != "prediction/b2:eval/Z"}
            with self.assertRaises(Invalid):
                S.replay_episode(ctx, plan, "J", rec, short, decode=False, step_fn=step)
            extra = {**members, "prediction/b9:eval/A": members["prediction/b2:eval/A"]}
            for dec in (False, True):
                with self.assertRaisesRegex(Invalid, "replayed predictions differ in number"):
                    S.replay_episode(ctx, plan, "J", rec, extra, decode=dec, step_fn=step)

    def test_step_process_sends_labels_only_for_calibration(self):
        """FB3: the step process refuses labels on a detector-only partition, and a calibration partition without them."""
        import broker as BR
        import step_child

        det, lab = np.zeros((4, 3), bool), np.zeros(4, bool)
        ctx = {"replay": {"lags": {"detector_only": 0, "calibration": 1}, "fields": {}}}
        index = {"b0:det": [0, "detector_only"], "b0:lab": [0, "calibration"]}
        for t, new, arrays in ((0, [["b0:det", "detector_only", 1]], [det, lab]),
                               (1, [["b0:det", "detector_only", 0], ["b0:lab", "calibration", 0]], [det, det])):
            fin, fout = io.BytesIO(), io.BytesIO()
            BR.send(fin, {"op": "init", "job": "J", "index": index})
            BR.send(fin, {"op": "step", "t": t, "new": new, "visible": sorted(k for k, _, _ in new)}, arrays)
            fin.seek(0)
            step_child.serve(ctx, lambda: (lambda *a: (None, {}, {})), lambda: None, fin, fout)
            fout.seek(0)
            self.assertEqual(BR.recv(fout)[0], {})
            self.assertIn("labels only for calibration", BR.recv(fout)[0]["error"])

    def test_bound_plan_and_one_broker_per_episode(self):
        import ledger2 as L
        d = self.tmp / "L" / ("e" * 64)
        L.claim(d, {"x": 1}, [1], b'{"J": []}')
        self.assertEqual(L.bound_plans(d)[0], {"J": []})
        (d / "PLAN.json").write_bytes(b'{"J": [1]}')
        with self.assertRaisesRegex(Exception, "bound plan differs"):
            L.bound_plans(d)
        L.broker_started(d, "r", "J")
        with self.assertRaisesRegex(L.AttemptRefused, "already started"):
            L.broker_started(d, "r", "J")

    def test_claim_screens_p1_intents(self):
        """Codex P2 P1-03: a seed with an intent in any inventory folder (P1 wrote no registry entry) is spent."""
        import ledger2 as L
        root = self.tmp / "L"
        (root / ("c" * 64) / "seeds").mkdir(parents=True)
        (root / ("c" * 64) / "seeds" / "77.intent").write_text("{}")
        with self.assertRaisesRegex(L.AttemptRefused, r"already spent in this repository: \['77'\]"):
            L.claim(root / ("d" * 64), {}, [77, 78], b"{}")

    def test_trace_item_and_spec(self):
        import study_p2 as S
        from strict import Invalid
        S.check_replay_spec(REPLAY)
        good = {"block": 1, "actions": {"A": "x0", "Z": "zero"},
                "output": {"g": 1.0, "change": False, "p_hat": 0.2, "agree": 0.6, "key": "x0"}}
        S.check_item(good, REPLAY, ["A", "Z"], True)
        for bad in ({**good, "output": {**good["output"], "extra": 1}}, {**good, "output": {**good["output"], "change": 0}},
                    {**good, "output": {**good["output"], "g": float("nan")}}, {**good, "actions": {"A": "x0"}},
                    {**good, "actions": {"A": "x0", "Z": ""}}):
            with self.subTest(bad), self.assertRaises(Invalid):
                S.check_item(bad, REPLAY, ["A", "Z"], True)
        with self.assertRaises(Invalid):
            S.check_item(good, REPLAY, ["A", "Z"], False)          # actions on a block with nothing to score
        for spec in ({**REPLAY, "lags": {"detector_only": -1, "calibration": 1}}, {**REPLAY, "fields": {}},
                     {**REPLAY, "fields": {"g": ["num", 1, 0]}}, {**REPLAY, "fields": {"g": ["float"]}}):
            with self.subTest(spec), self.assertRaises(Invalid):
                S.check_replay_spec(spec)

    def test_spend_registry_spans_inventories(self):
        import ledger2 as L
        root = self.tmp / "L"
        a, b = root / ("a" * 64), root / ("b" * 64)
        L.claim(a, {}, [1, 2], b"{}")
        L.bind(a, "r1")
        L.intent(a, "r1", "J", "k", 2, 3)
        with self.assertRaisesRegex(L.AttemptRefused, r"already spent in this repository: \['2'\]"):
            L.claim(b, {}, [2, 3], b"{}")
        L.claim(b, {}, [3], b"{}")
        L.bind(b, "r2")
        with self.assertRaisesRegex(L.AttemptRefused, "already spent"):
            L.intent(b, "r2", "J", "k", 2, 3)
        with self.assertRaisesRegex(L.AttemptRefused, "already launched"):
            L.claim(a, {}, [9], b"{}")

    def test_source(self):
        for p in PKG.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and "work" not in p.relative_to(PKG).parts:   # FB3: work/ is ignored
                b = p.read_bytes()
                self.assertNotIn(b"\r\n", b, p.name)
                for bad in (b"C:" + b"\\Users", b"LEN" + b"OVO"):
                    self.assertNotIn(bad, b, p.name)


if __name__ == "__main__":
    unittest.main()
