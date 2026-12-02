"""FB3 runner: the tests written to kill the P3 mutation run's survivors (outputs/qshift_p3_mutation_v1/tests/
test_p3_survivors.py), carried over to this runner, plus tests for the two survivors that run left untested
(worker_plan_digest, broker_manifest_plan): PLAN.json and ATTEMPT.json swapped together during a guarded run.
Claude's own tests, not independent. No Stim: the fake study's numpy draws.

  python -B -m unittest tests.test_survivors -v          (from outputs/qshift_fb3)
"""
from __future__ import annotations

import ast
import importlib
import json
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_runner as TR  # noqa: E402  (puts the FB3 runner package and its dependencies on sys.path)
import numpy as np  # noqa: E402

PLAN = [{"key": "a", "block": 0, "role": "detector_only", "rows": 5, "cols": 3, "seed": 1, "seed_key": "s1"},
        {"key": "b", "block": 0, "role": "calibration", "rows": 4, "cols": 3, "seed": 2, "seed_key": "s2"},
        {"key": "c", "block": 0, "role": "evaluation", "rows": 6, "cols": 3, "seed": 3, "seed_key": "s3"}]
SWAP = {f"outputs/qshift_fb3/tests/{n}": TR.PKG / "tests" / n for n in ("fake_swap.py", "fake_swap_import.py")}


class SurvivorTests(TR.Base):
    # ---------------------------------------------------------------- B2: view_not_a_copy
    def test_view_rows_are_copies_not_the_store(self):
        """A step that turns its view's array writable again and edits it must not reach the runner's store."""
        import study_p2 as S
        det, lab = np.zeros((2, 3), bool), np.ones(2, bool)
        store = {"c0": (0, "calibration", det, lab)}
        _, vdet, vlab = S.visible(store, 1, {"detector_only": 0, "calibration": 1})["c0"]
        self.assertFalse(np.shares_memory(vdet, det) or np.shares_memory(vlab, lab))
        try:
            vdet.flags.writeable = True
            vdet[:] = True
        except ValueError:
            pass
        self.assertFalse(det.any())

    # ---------------------------------------------------------------- B3: prediction_not_copied
    def test_emitted_prediction_is_not_the_decoders_array(self):
        """A decoder that edits an array it returned earlier cannot change an emitted prediction, even with an emitter
        that keeps the array. (P3's two emitters serialize at once, so with them this mutant is equivalent.)"""
        kept = []

        def step(ctx, job, t, state, view):
            return None, {"A": "k", "Z": "k"}, {"h": "x"}

        def decode(ctx, key, det):
            for p in kept:
                p ^= True
            out = det[:, 0].copy()
            kept.append(out)
            return out
        rows = TR.UnitTests._rows(3)
        _, preds = TR.UnitTests._loop(self, rows, step, decode)
        self.assertEqual(len(preds), 6)
        for (k, _a), p in preds.items():
            self.assertTrue(np.array_equal(p, rows[k][0][:, 0]))

    # ---------------------------------------------------------------- P1-06: entry_hash_after_import
    def test_unfrozen_entry_module_is_never_imported(self):
        """An entry module whose file is not frozen is refused before its import runs any of its code."""
        import study_p2 as S
        from strict import Invalid
        name = "p3m_sidefx_" + uuid.uuid4().hex[:8]
        marker = self.tmp / "imported.txt"
        (self.tmp / f"{name}.py").write_text(f"open({str(marker)!r}, 'w').close()\ndef step(*a):\n    return None\n")
        sys.path.insert(0, str(self.tmp))
        importlib.invalidate_caches()
        try:
            with self.assertRaisesRegex(Invalid, "module is not frozen"):
                S.resolve({"repo": str(self.tmp), "files": {}, "entry": {"step": f"{name}:step"}}, "step")
            self.assertFalse(marker.exists(), "the unfrozen module's code ran")
        finally:
            sys.path.remove(str(self.tmp))
            sys.modules.pop(name, None)

    # ---------------------------------------------------------------- P1-02: run_admission_scores
    def test_run_admission_does_not_score(self):
        """Static check of the run's admission call: check_evidence with its four arguments and no `score`, so the run
        phase reads no evaluation label. (A source-level test: the run happens inside the guard's subprocess.)"""
        tree = ast.parse((TR.PKG / "study_p2.py").read_text(encoding="utf-8"))
        calls = [kw.value.body for n in ast.walk(tree) if isinstance(n, ast.Call)
                 for kw in n.keywords if kw.arg == "admission" and isinstance(kw.value, ast.Lambda)]
        self.assertEqual(len(calls), 1)
        c = calls[0]
        self.assertTrue(isinstance(c, ast.Call) and getattr(c.func, "id", None) == "check_evidence")
        self.assertEqual((len(c.args), [k.arg for k in c.keywords]), (4, []))

    # ---------------------------------------------------------------- B1: ledger and admission layers
    def _episode(self):
        """A ledger holding one finished episode "J" of PLAN, drawn through a real Broker."""
        import broker as BR
        import ledger2 as L
        from strict import jbytes
        d = self.tmp / "L" / ("0" * 64)
        L.claim(d, {}, [e["seed"] for e in PLAN], jbytes({"J": PLAN}))
        L.bind(d, "r")
        L.broker_started(d, "r", "J")

        def sampler(ctx, job, e):
            rng = np.random.default_rng(e["seed"])
            det = rng.random((e["rows"], e["cols"])) < 0.3
            return det if e["role"] == "detector_only" else (det, rng.random(e["rows"]) < 0.5)
        b = BR.Broker(d, "r", "J", PLAN, sampler, ["A", "Z"], {})
        b.plan_sha256 = L.bound_plans(d)[1]
        b.draw("a")
        b.draw("b")
        det = b.draw("c")[0]
        for arm in ("A", "Z"):
            b.predict("c", arm, det[:, 0].copy())
        raw, meta, seeds = b.finish()
        rec = {"job": "J", "seeds": seeds, "evidence": meta, "trace": [], "run_id": "r", "archive_sha256": "0" * 64}
        study = SimpleNamespace(identity={"i": 1}, jobs=["J"], freeze={"workers": 1, "arms": ["A", "Z"]},
                                plans={"J": [dict(e) for e in PLAN]})
        body = {"identity": {"i": 1}, "jobs": ["J"], "workers": 1, "run_id": "r"}
        return d, study, body, rec, raw

    def test_ledger_refuses_a_broker_for_no_job(self):
        """brokers_equal_jobs: an extra broker start in the ledger is refused by the ledger check."""
        import ledger2 as L
        from strict import Invalid
        d, *_ = self._episode()
        L.check(d, "r", {"J": PLAN})
        L.broker_started(d, "r", "ghost")
        with self.assertRaisesRegex(Invalid, "brokers started differ from the jobs"):
            L.check(d, "r", {"J": PLAN})

    def test_admission_refuses_a_bound_plan_that_is_not_the_frozen_one(self):
        """evidence_bound_plan: PLAN.json and ATTEMPT.json consistent with each other but not with the plan function."""
        import study_p2 as S
        from strict import Invalid, jbytes
        d, study, body, rec, raw = self._episode()
        study.plans = {"J": [dict(e) for e in PLAN[:2]]}
        with self.assertRaisesRegex(Invalid, "the bound plan differs from the frozen plan function's"):
            S.check_evidence(study, body, {"J": (jbytes(rec), raw)}, d)

    def test_admission_refuses_a_record_from_another_plan(self):
        """record_plan_digest: a record whose broker manifest names another plan digest."""
        import study_p2 as S
        from strict import Invalid, jbytes
        d, study, body, rec, raw = self._episode()
        rec["evidence"]["manifest"]["plan_sha256"] = "f" * 64
        with self.assertRaisesRegex(Invalid, "the record's plan is not the bound one"):
            S.check_evidence(study, body, {"J": (jbytes(rec), raw)}, d)

    # ---------------------------------------------------------------- B1: the broker's own entry checks
    def test_broker_start_checks_its_attempt_guard_and_job(self):
        """broker_run_holds_attempt, broker_guard_open, broker_in_guard_job: a broker process started outside a held
        attempt, an open guard or the guard's job refuses with that reason and starts no episode."""
        import broker as BR
        import ledger2 as L
        from strict import jbytes
        repo, _ = TR.build_repo(self.tmp)
        d = TR.ledger_of(repo)
        L.claim(d, {}, [9001], jbytes({"AA_e0": []}))
        L.bind(d, "r1")

        def init(run_id):
            p = subprocess.Popen(TR.PY + [str(repo / "outputs/qshift_fb3/broker.py"), TR.FREEZE],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=repo)
            try:
                BR.send(p.stdin, {"op": "init", "run_id": run_id, "job": "AA_e0"})
                p.stdin.flush()
                return BR.recv(p.stdout)[0].get("error", "")
            finally:
                p.stdin.close()
                p.wait(60)
                p.stdout.close()
        for run_id, prep, msg in (("r2", None, "this run does not hold the attempt"),
                                  ("r1", None, "the run guard is not open"),
                                  ("r1", "START", "not inside the run guard's job")):
            if prep:
                (d / "guard").mkdir(exist_ok=True)
                (d / "guard" / "START.json").write_text(json.dumps({}))
            with self.subTest(msg=msg):
                self.assertIn(msg, init(run_id))
                self.assertFalse((d / "brokers").exists() and any((d / "brokers").iterdir()))

    # ---------------------------------------------------------------- B1: worker_plan_digest, broker_manifest_plan
    def _swapped_run(self, step_entry):
        """A one-worker guarded run whose step module swaps PLAN.json and ATTEMPT.json together once."""
        keep = dict(TR.COPY)
        TR.COPY.update(SWAP)
        try:
            repo, head = TR.build_repo(self.tmp, entry={"step": step_entry}, mutate=lambda fz: fz.update(workers=1))
        finally:
            TR.COPY.clear()
            TR.COPY.update(keep)
        run = self.tmp / "run"
        rc, out = TR.cli(repo, "run", run, head)
        self.assertTrue((self.tmp / "plan_swapped").exists(), "the attack did not run")
        self.assertNotEqual(rc, 0)
        self.assertEqual(json.loads((run / "CLOSE.json").read_text())["outcome"], "failed")
        return out

    def test_broker_drawing_from_a_swapped_plan_fails_the_episode(self):
        """broker_manifest_plan: swapped after the worker's plan check and before its broker starts, so the broker binds
        the swapped plan; the worker refuses the episode on the broker's manifest."""
        out = self._swapped_run("fake_swap_import:step")
        self.assertIn("the broker drew from another plan", out)
        self.assertNotIn("the bound plan differs from the run's", out)

    def test_worker_meeting_a_swapped_plan_refuses_its_episode(self):
        """worker_plan_digest: swapped during the first episode's steps; the next episode's worker refuses at its start."""
        out = self._swapped_run("fake_swap:step")
        self.assertIn("the bound plan differs from the run's", out)
        self.assertNotIn("the broker drew from another plan", out)


if __name__ == "__main__":
    import unittest
    unittest.main()
