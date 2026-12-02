"""FB3 study tests (plan section 3.C). No Stim sampling: the sampler is never called here.

FB2's 72 committed development records stand in for a run where a run's output is needed: their keys, alarms and
per-block errors are re-shaped into FB3 records and scores. That tests FB3's reconstruction, criteria and decision
against FB2's committed analysis; it is not a fidelity check of the controller (that is Stage 2, which samples)."""
from __future__ import annotations

import json
import numpy as np
import sys
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
OUT = PKG.parent
sys.path.insert(0, str(PKG))
import fb3_config as C  # noqa: E402,I001
import fb3_analyze as A  # noqa: E402
import fb3_reconstruct as RC  # noqa: E402
import fb3_study as S  # noqa: E402

FB2 = OUT / "qshift_fb2"


def fb2_records():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FB2 / "results" / "dev" / "records").glob("*.json"))]


def as_fb3(rec):
    """An FB2 record as FB3's (record, scores, params)."""
    ids = {}
    for x in rec["fb1"]["identifications"]:
        ids.setdefault(x["alarm"] + x["L"] - 1, []).append(x)
    by_t = {b["block"]: b for b in rec["blocks"]}
    trace = []
    for t in range(C.BLOCKS):
        out = {"g_prev": -1.0, "alarm": False, "alarm_block": -1, "seg0": 0, "L": 0, "ident": "", "diag": "",
               **{f"src_{a}": "" for a in S.SRC_ARMS}}
        if t < C.WINDOW:
            trace.append({"block": t, "actions": {}, "output": out})
            continue
        b = by_t[t]
        a = b["fb1"]["alarm_block"]
        acts = {k: b["keys"][k] for k in C.FB3_ARMS if k != "A_nominal"}
        acts["A_nominal"] = C.PLAIN_NOMINAL
        out.update({"alarm": b["alarm"], "alarm_block": -1 if a is None else a, "L": b["L"],
                    "ident": json.dumps(ids[t]) if t in ids else "",
                    **{f"src_{k}": b["source"].get(k, "") or "" for k in S.SRC_ARMS}})
        trace.append({"block": t, "actions": acts, "output": out})
    parts = {f"b{b['block']:02d}:eval": {a: b["errors"][a] for a in C.FB3_ARMS} for b in rec["blocks"]}
    totals = {a: sum(p[a] for p in parts.values()) for a in C.FB3_ARMS}
    return {"trace": trace}, {"totals": totals, "partitions": parts}, rec["params"]


class ReconstructionTests(unittest.TestCase):
    def test_idk_truth_table(self):
        k = RC.idk_key
        self.assertEqual(k(10, None, "bank:B", "bank:A", 3), "bank:A")            # no alarm yet
        self.assertEqual(k(10, 10, "bank:B", "bank:A", 3), "bank:B")              # alarm block
        self.assertEqual(k(12, 10, "bank:B", "bank:A", 3), "bank:B")              # t - a = 2 < 3
        self.assertEqual(k(13, 10, "bank:B", "bank:A", 3), "bank:A")              # expired
        self.assertEqual(k(12, 10, "bank:B", "bank:A", 2), "bank:A")              # IDK2 expires sooner
        self.assertEqual(k(29, 10, "bank:B", "bank:A", None), "bank:B")           # IDK never expires
        self.assertEqual(k(11, 10, "bank:OFF", "bank:A", 3), "bank:A")            # never OFF
        self.assertEqual(k(16, 15, "class:7", "bank:A", 3), "class:7")            # a re-alarm restarts the window

    def test_reconstruction_equals_fb2s_recorded_keys(self):
        """On all 72 FB2 records: FB3's independent rule gives exactly FB2's recorded IDK3, IDK2 and IDK keys, ID equals
        W0F before the first alarm, and the alarm block agrees with the alarms."""
        recs = fb2_records()
        self.assertEqual(len(recs), 72)
        for rec in recs:
            r, _, prm = as_fb3(rec)
            s = rec["schedule"]
            bad = RC.check_episode(r["trace"], lambda t, s=s, prm=prm: C.block_state(s, t, prm), C.BLOCKS, C.WINDOW,
                                   C.FB3_ARMS, C.PLAIN_NOMINAL)
            self.assertEqual(bad, [], f"{s}_e{rec['episode']}")

    def test_reconstruction_catches_edits(self):
        rec = next(r for r in fb2_records() if r["schedule"] == "U_IN" and r["fb1"]["identifications"])
        r, _, prm = as_fb3(rec)
        truth = lambda t: C.block_state("U_IN", t, prm)  # noqa: E731
        args = (truth, C.BLOCKS, C.WINDOW, C.FB3_ARMS, C.PLAIN_NOMINAL)
        a = next(i for i in r["trace"] if i["output"]["alarm"])["block"]
        tested = []
        for arm, val in (("IDK3", "bank:ZZ"), ("ORACLE", "bank:ZZ"), ("STATIC", "bank:ZZ"), ("A_nominal", "bank:A")):
            t = a if arm in ("IDK3",) else C.WINDOW + 1
            edited = json.loads(json.dumps(r["trace"]))
            if edited[t]["actions"][arm] == val:
                continue
            edited[t]["actions"][arm] = val
            self.assertTrue(RC.check_episode(edited, *args), arm)
            tested.append(arm)
        self.assertEqual(tested, ["IDK3", "ORACLE", "STATIC", "A_nominal"])
        edited = json.loads(json.dumps(r["trace"]))
        edited[a]["output"]["alarm_block"] = a + 1
        self.assertTrue(RC.check_episode(edited, *args))
        edited = json.loads(json.dumps(r["trace"]))
        edited[0]["actions"] = {"W0F": "bank:A"}
        self.assertTrue(RC.check_episode(edited, *args))


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recs = fb2_records()
        cls.records, cls.scores, cls.params = {}, {}, {}
        for rec in recs:
            job = f"{rec['schedule']}_e{rec['episode']}"
            cls.records[job], cls.scores[job], cls.params[job] = as_fb3(rec)
        cls.fb2 = json.loads((FB2 / "results" / "analysis1" / "ANALYSIS.json").read_text(encoding="utf-8"))

    def test_criteria_and_decision_equal_fb2s_committed_analysis(self):
        """FB3's criteria are FB2's, unchanged: on FB2's records they give FB2's committed criteria for every ID arm,
        and the decision for IDK3 (ADVANCE)."""
        doc = A.admit(None, self.records, self.scores, self.params)
        for arm in A.ID_ARMS:
            self.assertEqual(json.loads(json.dumps(doc["criteria"][arm])), self.fb2["criteria"][arm], arm)
        self.assertTrue(doc["decision"]["ADVANCE"])
        self.assertEqual(doc["decision"]["failed"], [])
        self.assertFalse(doc["decision"]["line_stops"])
        self.assertIn("B1", doc["estimands"])
        iv = doc["b1_share_interval_reported_only"]
        self.assertEqual(iv["resamples"], 10_000)
        self.assertLessEqual(iv["q025"], doc["criteria"]["IDK3"]["B1"]["share"])
        self.assertLessEqual(doc["criteria"]["IDK3"]["B1"]["share"], iv["q975"])
        self.assertEqual(doc, A.admit(None, self.records, self.scores, self.params))     # deterministic

    def test_admit_refuses_when_the_reconstruction_disagrees(self):
        recs = json.loads(json.dumps(self.records))
        job = next(j for j in recs if j.startswith("RX"))
        recs[job]["trace"][C.WINDOW]["actions"]["IDK3"] = "bank:ZZ"
        with self.assertRaisesRegex(ValueError, "reconstruction disagrees"):
            A.admit(None, recs, self.scores, self.params)

    def test_any_failure_stops_the_line(self):
        """F07: FB2's decide left a B4-only failure out of line_stops."""
        ok = {"B1": {"pass": True}, "B2": {"pass": True}, "B3": {"pass": True}, "B4": {"pass": True}, "ADVANCE": True}
        for k in ("B1", "B2", "B3", "B4"):
            arm = {**ok, k: {"pass": False}, "ADVANCE": False}
            d = A.decide({a: (arm if a == C.PRIMARY else ok) for a in A.ID_ARMS})
            self.assertTrue(d["line_stops"], k)
            self.assertEqual(d["failed"], [k])
        both = {**ok, "B1": {"pass": False}, "B4": {"pass": False}, "ADVANCE": False}
        self.assertTrue(A.decide({a: both for a in A.ID_ARMS})["line_stops"])
        self.assertFalse(A.decide({a: ok for a in A.ID_ARMS})["line_stops"])


class SelectionTests(unittest.TestCase):
    def test_panels_are_new_and_sized(self):
        sel = json.loads((PKG / "SELECTION_FB3.json").read_text(encoding="utf-8"))
        self.assertEqual({p: len(v) for p, v in sel["panels"].items()}, {"U_IN": 16, "U_OUT4": 12, "U_OUT5": 12})
        for nm in ("qshift_fb1/SELECTION_FB1.json", "qshift_fb2/SELECTION_FB2.json"):
            prior = json.loads((OUT / nm).read_text(encoding="utf-8"))
            self.assertEqual(sel["classes"], prior["classes"] if "classes" in prior else sel["classes"])
            for p, v in sel["panels"].items():
                self.assertFalse({tuple(x["support"]) for x in v} & {tuple(x["support"]) for x in prior["panels"][p]}, (nm, p))
        self.assertEqual(C.FB1_STATES["IN00"], tuple(sel["panels"]["U_IN"][0]["support"]))


class PlanTests(unittest.TestCase):
    def test_plan_and_book(self):
        p = S.plan(None, "U_IN_e3")
        self.assertEqual(len(p), C.BLOCKS * 2 + len(C.SCORED))
        self.assertEqual({e["seed_key"] for e in p}, {k for k in S.seed_keys({"U_IN": 4}) if ":U_IN:e3:" in k})
        for t in range(C.BLOCKS):
            roles = [e["role"] for e in p if e["block"] == t]
            self.assertEqual(roles, ["detector_only", "calibration"] + (["evaluation"] if t >= C.WINDOW else []))
        self.assertEqual(len(S.seed_keys(S.episodes())), 72 * (C.BLOCKS * 2 + len(C.SCORED)))
        self.assertEqual(S.REPLAY["lags"], {"detector_only": 1, "calibration": 1})

    def test_model_of_keys(self):
        import ad2
        self.assertEqual(S.model_of("bank:A")[1], C.support("A"))
        self.assertEqual(S.model_of(ad2.NOMKEY)[1], None)
        k = ad2.model_key({"flagged": False, "p_hat": 0.0012345678901, "b_hat": 3.25}, (4, 9))
        m, sup = S.model_of(k)
        self.assertEqual(sup, (4, 9))
        self.assertEqual(json.loads(k)[1], 0.0012345678901)
        with self.assertRaises(ValueError):
            S.model_of('["x", 1, 2, null]')

    def test_controller_never_reads_the_truth(self):
        """The step's code path names no truth source: no params file, no block_state, no seed book."""
        import inspect
        src = inspect.getsource(S.Controller) + inspect.getsource(S.step)
        for bad in ("_params", "block_state", "truth_of", "PARAMS_FILE", "seeds"):
            self.assertNotIn(bad, src)
        self.assertIn("truth_sup = None", src)


class FreezeTests(unittest.TestCase):
    def test_discovered_roots_are_a_fixed_point(self):
        """freeze_fb3.discover: from the declared roots alone every module loads from the same file (it refuses
        otherwise), and the frozen set holds the study, the runner, the step process and the controller's data."""
        import freeze_fb3 as F
        roots, mods, opened = F.discover(OUT.parent)
        self.assertEqual(roots[:len(F.RUNNER_ROOTS)], F.RUNNER_ROOTS)
        for rel in ("fb3_study.py", "fb3_analyze.py", "fb3_reconstruct.py", "fb3_config.py", "step_child.py", "study_p2.py"):
            self.assertIn(f"{F.REL}/{rel}", mods)
        self.assertIn(F.TRAINING, opened)
        self.assertIn(f"{F.REL}/SELECTION_FB3.json", opened)
        self.assertTrue(all((OUT.parent / m).is_file() for m in mods))
        self.assertIn("outputs/qshift_adapt2/features.py", opened)      # loaded by file path, not in sys.modules
        ident = F.ident_files(OUT.parent)
        self.assertIn("outputs/qshift_fb2/ident_child.py", ident)
        self.assertTrue(all((OUT.parent / f).is_file() for f in ident))
        self.assertFalse([f for f in set(mods) | set(opened) | ident if any(m in Path(f).name for m in F.SEAL_MARKERS)])

    def test_runner_screened_recounts_like_the_runner(self):
        """prepare_fb3.runner_screened keeps a chain file only when its SEED_FIELDS hold exactly the screened count."""
        import prepare_fb3 as P
        for r in ("qshift_p1_launcher", "qshift_v11_p0_hotfix", "qshift_decoder_bank_v11", "qshift_decoder_bank_v8"):
            if str(OUT / r) not in sys.path:
                sys.path.append(str(OUT / r))
        import study_p2 as SP
        self.assertEqual(P.SEED_FIELDS, SP.SEED_FIELDS)
        rel = "outputs/qshift_fb2/FB2_SEEDS.json"
        n = len(set(json.loads((OUT.parent / rel).read_bytes())["seeds"].values()))
        rec = {rel: {"values": n}, "outputs/qshift_fb1/FB1_SEEDS.json": {"values": 1}, "outputs/none.json": {"values": 1}}
        self.assertEqual(set(P.runner_screened(rec)), {rel})


class IdentityTests(unittest.TestCase):
    def test_key_identity_and_preflight(self):
        """P1-11: a key's identity is deterministic and differs between keys; preflight passes a key whose identity
        equals the frozen file's and refuses one whose identity differs or is missing."""
        from unittest import mock
        keys = ["bank:A", "bank:B", C.PLAIN_NOMINAL]
        ids = {k: S.key_identity(k) for k in keys}
        self.assertEqual(ids, {k: S.key_identity(k) for k in keys})
        self.assertEqual(len({v["dem"] for v in ids.values()}), 3)
        self.assertIn("LdpcBPOSD", ids["bank:A"]["backend"])
        with mock.patch.object(S, "_identity", return_value=ids):
            self.assertEqual(S.preflight(keys), {k: "ok" for k in keys})
        bad = {**ids, "bank:B": {**ids["bank:B"], "dem": "0" * 64}}
        bad.pop("bank:A")
        with mock.patch.object(S, "_identity", return_value=bad):
            rep = S.preflight(keys)
        self.assertEqual(rep[C.PLAIN_NOMINAL], "ok")
        self.assertIn("identity differs", rep["bank:A"])
        self.assertIn("identity differs", rep["bank:B"])


    def test_support_order_does_not_change_the_dem(self):
        """model_of rebuilds an estimate key's support in the key's (sorted) order; FB2 decoded with the learner's
        order. The burst is one CORRELATED_ERROR over the support, so the l2 DEM is the same either way."""
        import brt
        import re1
        from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
        sp = brt.zspec(0.003, 1.0)
        for sup in ((20, 29, 38), (4, 9, 17, 30)):
            dems = [str(m.build_candidate_circuit(sp, re1.R.L2_PRIOR, q).detector_error_model(
                decompose_errors=False, approximate_disjoint_errors=True)) for q in (sup, tuple(reversed(sup)))]
            self.assertEqual(dems[0], dems[1])


class SeedTests(unittest.TestCase):
    def test_derived_seeds_avoid_every_screened_inventory(self):
        """prepare_fb3's derivation (spawned child, as in the real run): new values outside the union of the chain, DB8,
        FB1 and FB2 inventories; the union is FB2's union plus FB2's own seeds. Nothing is written."""
        from multiprocessing import get_context
        import prepare_fb3 as P
        with get_context("spawn").Pool(1) as pool:
            out, rec, n = pool.apply(P._derive_all, (["fb3:test:a", "fb3:test:b"],))
        fb2 = json.loads((FB2 / "FB2_SEEDS.json").read_text(encoding="utf-8"))
        t80 = json.loads((OUT / "qshift_bposd_target80_v1" / "DEV_SEEDS.json").read_text(encoding="utf-8"))
        t80v = set(t80["seeds"].values()) | set(t80["rehearsal_seeds"].values())
        self.assertGreaterEqual(n, fb2["union_screened"] + len(set(fb2["seeds"].values())))
        self.assertEqual(rec["outputs/qshift_bposd_target80_v1/DEV_SEEDS.json"]["values"], len(t80v))
        self.assertIn("outputs/qshift_fb2/FB2_SEEDS.json", rec)
        self.assertFalse(set(out.values()) & (set(fb2["seeds"].values()) | t80v))
        self.assertEqual(len(set(out.values())), 2)
        self.assertTrue(all(0 <= v < 2 ** 31 for v in out.values()))
        self.assertEqual(set(P.runner_screened(rec)), set(rec))          # every chain file re-counts under the runner


class FidelityHarnessTests(unittest.TestCase):
    """fidelity_fb3 without sampling: its seed lookup and its comparison, on the committed reference records."""

    def test_seed_lookup_gives_the_reference_runs_seeds(self):
        import fidelity_fb3 as FD
        for mode, s, e in FD.EPISODES:
            ref = json.loads((FD.REFS[mode] / f"{s}_e{e}.json").read_text(encoding="utf-8"))
            prm, seed = FD.setup(mode, s, e)
            truth = S.truth_of(prm, s)
            keys = [x["key"] for x in S.plan(None, f"{s}_e{e}")]
            self.assertEqual({k: seed(k) for k in keys}, ref["seeds"], (mode, s, e))
            self.assertEqual([truth(t) for t in range(C.BLOCKS)], ref["states"], (mode, s, e))

    def test_controller_runs_in_its_own_process(self):
        """The real controller, in fidelity_step.py's process over the run's protocol, through the runner's loop: numpy
        rows (no Stim) for blocks 0..WINDOW and a stub decoder. It returns every controller arm at the first scored
        block, and on close it records the files it loaded."""
        import tempfile
        import fidelity_fb3 as FD
        for r in ("qshift_p1_launcher", "qshift_v11_p0_hotfix", "qshift_decoder_bank_v11", "qshift_decoder_bank_v8"):
            if str(OUT / r) not in sys.path:
                sys.path.append(str(OUT / r))
        import study_p2 as SP
        plan = [e for e in S.plan(None, "RX_e1") if e["block"] <= C.WINDOW]
        rng = np.random.default_rng(1)

        def rows(e):
            x = rng.random((e["rows"], e["cols"])) < 0.002
            return x, (rng.random(e["rows"]) < 0.5 if e["role"] == "calibration" else None)
        with tempfile.TemporaryDirectory() as d:
            tp = Path(d) / "trace.json"
            step = FD.fidelity_step("RX_e1", plan, tp)
            try:
                trace = SP.run_steps({"replay": S.REPLAY, "arms": list(C.FB3_ARMS)}, "RX_e1", plan, step,
                                     lambda c, k, x: np.zeros(len(x), bool), rows, lambda *a: None,
                                     lambda c, j, t: {"ORACLE": "bank:A"} if t >= C.WINDOW else {})
            finally:
                step.close()
            files = json.loads(tp.read_text(encoding="utf-8"))
        self.assertEqual([i["block"] for i in trace], list(range(C.WINDOW + 1)))
        self.assertEqual(set(trace[-1]["actions"]), set(C.FB3_ARMS))
        self.assertTrue({"outputs/qshift_fb3/fb3_study.py", "outputs/qshift_adaptive_robust_v1/ad2.py",
                         "outputs/qshift_decoder_bank_v1/TRAINING.json"} <= set(files))

    def test_arm_coverage(self):
        import fidelity_fb3 as FD
        self.assertEqual(FD.arms_for("fb2"), list(C.FIDELITY_ARMS))
        self.assertEqual(FD.arms_for("db6"), ["W0F", "AD3", "STATIC", "A_nominal", "ORACLE"])

    def test_compare_passes_on_the_record_and_catches_edits(self):
        import fidelity_fb3 as FD
        ref = json.loads((FB2 / "results" / "dev" / "records" / "RX_e1.json").read_text(encoding="utf-8"))
        r, _, prm = as_fb3(ref)
        truth = lambda t: C.block_state("RX", t, prm)  # noqa: E731
        rng = np.random.default_rng(0)
        bits = {f"b{b['block']:02d}_{a}": np.packbits(rng.integers(0, 2, C.EVAL_PER_BLOCK).astype(bool))
                for b in ref["blocks"] for a in C.FB3_ARMS}
        mine = {"trace": r["trace"], "seeds": dict(ref["seeds"]), "bits": {k: v.copy() for k, v in bits.items()},
                "errors": {f"b{b['block']:02d}": {a: b["errors"][a] for a in C.FB3_ARMS} for b in ref["blocks"]}}
        d = FD.compare("fb2", "RX", 1, mine, ref, bits, truth)
        self.assertTrue(d["pass"], d)
        for edit, check in ((lambda m: m["errors"]["b10"].__setitem__("IDK3", -1), "errors"),
                            (lambda m: m["bits"]["b10_ORACLE"].__setitem__(0, m["bits"]["b10_ORACLE"][0] ^ 1), "archive_bits"),
                            (lambda m: m["seeds"].__setitem__("b10:eval", 1), "seeds"),
                            (lambda m: m["trace"][10]["actions"].__setitem__("AD3", "bank:ZZ"), "keys"),
                            (lambda m: m["trace"][10]["output"].__setitem__("L", 9), "alarms")):
            m = json.loads(json.dumps({k: v for k, v in mine.items() if k != "bits"}))
            m["bits"] = {k: v.copy() for k, v in bits.items()}
            edit(m)
            d = FD.compare("fb2", "RX", 1, m, ref, bits, truth)
            self.assertFalse(d[check], check)
            self.assertFalse(d["pass"], check)


if __name__ == "__main__":
    unittest.main()
