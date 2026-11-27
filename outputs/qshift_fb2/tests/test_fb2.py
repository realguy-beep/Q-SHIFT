"""FB2 tests (FB1's, adapted, plus the IDK arms and the FB1 replay): config and selection, the support/truth extensions, loop = DB8 + FB1 lines, the ID arm truth table, the
identification windows, the identification process against ADAPT2/3's frozen code, exact-model naming, criteria on
hand-built rows, run-guard wiring, a sampler-free synthetic run (truth invariance and causality), seeds, no seal, LF."""
from __future__ import annotations

import inspect
import json
import sys
import tempfile
import unittest
from multiprocessing import get_context
from pathlib import Path

import numpy as np

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import fb2_config as C  # noqa: E402
import fb2_analyze as A  # noqa: E402
import fb2_core as FC  # noqa: E402
import fb2_run as R  # noqa: E402

SEL = json.loads((PKG / "SELECTION_FB2.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ helpers run in spawned children (ADAPT code there)
def _child_selection():
    sys.path.insert(0, str(PKG))
    import select_fb2
    return json.loads(json.dumps(select_fb2.select()))


def _child_rule_checks():
    """Carry('A') is ADAPT2's carry; rule_at(g) is ADAPT2's Rule at g; tau is ADAPT3's."""
    sys.path.insert(0, str(PKG))
    import ident_child as IC
    a, b = IC.Carry("A"), IC.A2.Carry()
    ok = {"carry_A": all(np.array_equal(a.rate[g], b.rate[g]) for g in IC.A2.CARRY)}
    bank = [("SEEN", len(IC.R.bank_signatures()), (), v) for v in IC.R.bank_signatures().values()]
    full = IC.A2.Rule("F0", bank)
    for g in (0.9, 1.05):
        keep = IC.A2.CARRY
        IC.A2.CARRY = (g,)
        one = IC.A2.Rule("F0", bank)
        IC.A2.CARRY = keep
        ok[f"rule_{g}"] = all(np.array_equal(getattr(one, f)[g], getattr(full, f)[g]) for f in ("a", "W", "mu"))
    ok["carry_restored"] = IC.A2.CARRY == (0.85, 0.90, 0.95, 1.00, 1.05, 1.10, 1.15)
    ok["tau"] = IC.taus() == {"1": 2384.5267927581094, "2": 2427.689445493867}
    sp = IC.R.S.SPEC
    from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
    ok["circuit"] = str(m.build_candidate_circuit(sp, 0.01, (1, 5, 36))) == IC.A2.circuit_text((1, 5, 36), 1.0, 0.01)
    return ok


def _child_exact_naming(idx):
    """Exact-model statistics of three U_IN classes and of A before: the identifier names and accepts each."""
    sys.path.insert(0, str(PKG))
    import ident_child as IC
    from ident_child import A1, Q, R
    ident = IC.Identifier()
    f0, f1 = R.features("F0"), R.features("F1")
    base0, base1 = A1.base_at(f0, 1.0), A1.base_at(f1, 1.0)
    pre = 12_000 * (1 - Q.model_mean(base0, Q.burst_signs(R.bank_signatures()["A"], f0), 0.01)) / 2
    out = []
    for c in idx:
        mu = Q.model_mean(base1, Q.burst_signs(A1.classes_in()[c][3], f1), 0.01)
        out.append(ident("A", pre, 12_000, 2000 * (1 - mu) / 2, 2000))
    return out


STATES9 = ["OFF"] * 6 + ["B", "B", "B"]
PARTS = {"det": 1, "lab": 2, "eval": 3}


def _seed(t, p):
    return 1_000 * t + PARTS[p]


def _mini(args):
    perturb, out = args
    sys.path.insert(0, str(PKG))
    import fb2_config as CC
    import ad2
    import db_core as D
    import fb2_run as RD
    import stim

    def no_sampler(*a, **k):
        raise AssertionError("stim sampler used")
    stim.Circuit.compile_detector_sampler = no_sampler
    stim.Circuit.compile_sampler = no_sampler
    tpl = {k: np.array(v) for k, v in json.loads((CC.DB1 / "TRAINING.json").read_text(encoding="utf-8"))["templates"].items()}

    def sample(state, n, sd):
        t, code = divmod(sd, 1_000)
        part = {v: k for k, v in PARTS.items()}[code]
        st = state
        if part == "det" and ((perturb == "future_det" and t == 8) or (perturb == "det7" and t == 7)):
            st = "A"
        rng = np.random.default_rng(sd)
        x = (rng.random((n, tpl["OFF"].size)) < tpl[st]).astype(np.uint8)
        y = (rng.random(n) < 0.03).astype(np.uint8)
        if perturb == "eval" and part == "eval":
            y = 1 - y
        return x, y
    CC.BLOCKS = len(STATES9)
    RD._setup = lambda mode, s, e: ((lambda t: STATES9[t]), _seed, 64, {}, [6])
    D.sample = sample
    if perturb == "truth_meta":
        est = ad2.estimate
        ad2.estimate = lambda dets, labx, laby, classes, truth_sup: est(dets, labx, laby, classes, CC.support("A"))
    Path(out, "records").mkdir(parents=True, exist_ok=True)
    RD.episode_job(("mini", "MINI", 0, out))
    return json.loads(Path(out, "records", "MINI_e0.json").read_text(encoding="utf-8"))


def _ids(rec, upto):
    return [({a: b["keys"][a] for a in C.ID_ARMS}, b["fb1"]) for b in rec["blocks"] if b["block"] <= upto], \
        [x for x in rec["fb1"]["identifications"] if x["alarm"] - 1 + x["L"] <= upto]


# ------------------------------------------------------------------ tests
class ConfigTests(unittest.TestCase):
    def test_config(self):
        self.assertEqual(sum(C.EPISODES.values()), 72)
        self.assertEqual(sum(C.INBANK.values()), 24)
        self.assertEqual(C.ARMS, C.C8.ARMS + ("ID", "IDK3", "IDK2", "IDK"))
        self.assertEqual(C.PRIMARY, "IDK3")
        self.assertTrue(all(k.startswith("fb2:") for k in C.all_keys()))
        self.assertEqual(C.block_key("RX", 1, 3, "det", "fb1"), "fb1:RX:e1:b03:det")
        prm = C.episode_params("U_IN", 3, 7)
        self.assertEqual(prm["x"], "IN03")
        self.assertEqual([C.block_state("U_IN", t, prm) for t in (prm["onset"] - 1, prm["onset"], 29)], ["A", "IN03", "IN03"])
        self.assertEqual(C.episode_params("U_NEAR", 0, 7)["x"], "UN")
        self.assertEqual(C.support("UN"), (7, 14, 42))
        self.assertEqual(len([k for k in C.FB1_STATES if k[:2] in ("IN", "O4", "O5")]), 40)
        self.assertEqual((C.B1_GAP_SHARE, C.UNKNOWN_EPISODE_CAP, C.BLOCK_CAP, C.INBANK_EPISODE_CAP), (0.5, 12, 24, 24))

    def test_extensions(self):
        import db_config as DC
        import db_core as D
        import mm_contract as K
        self.assertIs(DC.support, C.support)
        for s in C.STATES + ("E", "UF", "UO"):
            self.assertEqual(C.support(s), C._support8(s))
        cl = K.B.load_classes()
        for s, sup in C.FB1_STATES.items():
            f = D.class_flip(sup, cl)
            self.assertEqual(f == (None, None), s[:2] in ("O4", "O5"), s)

    def test_selection_reproduces(self):
        with get_context("spawn").Pool(1) as pool:
            self.assertEqual(pool.apply(_child_selection), SEL)
        self.assertTrue(all(c["builds"] for c in SEL["classes"]))
        self.assertEqual(len(SEL["classes"]), 502)
        self.assertFalse(any(SEL["skipped_not_building"].values()))
        old = json.loads((PKG.parent / "qshift_fb1" / "SELECTION_FB1.json").read_text(encoding="utf-8"))
        self.assertEqual(SEL["classes"], old["classes"])
        for p, v in SEL["panels"].items():
            self.assertEqual(len(v), len(old["panels"][p]))
            self.assertFalse({tuple(x["support"]) for x in v} & {tuple(x["support"]) for x in old["panels"][p]}, p)


class LoopTests(unittest.TestCase):
    def test_loop_is_db8_plus_marked_lines(self):
        mine = [x for x in inspect.getsource(R.episode_job).splitlines() if not x.rstrip().endswith("# FB1")]
        self.assertEqual(mine, inspect.getsource(R.R8.episode_job).splitlines())
        self.assertEqual(inspect.getsource(R.episode_job).count("# FB1"), 17)

    def test_wiring(self):
        body = inspect.getsource(R.cmd_run)
        for need in ("RK.check_revision(expected_head, FREEZE_REL, fz[\"code_head\"], _git, (RESULTS_REL,))",
                     "RK.check_runtime(fz[\"runtime\"])", "check_freeze(fz)", "all_pass", "RK.Reservation(run",
                     "RK.run_jobs(jobs, episode_job, run, _outputs", "run = RUN_DIR", "_prepare_run(run)"):
            self.assertIn(need, body)
        self.assertNotIn("except", body)
        self.assertIn('("fb2", s, e, str(run))', body)

    def test_freeze_covers_the_child(self):
        fs = R.child_files()
        self.assertIn("outputs/qshift_adapt3/results/analysisB1/TABLE.json", fs)
        self.assertIn("outputs/qshift_adapt2/features.py", fs)


class ArmTests(unittest.TestCase):
    def run_arm(self, arm, alarms, d1, d2, w0f=None):
        w0f = w0f or {t: f"w{t}" for t in range(6, 14)}
        calls = []

        def dec(L):
            calls.append(L)
            return {1: d1, 2: d2}[L]
        return [arm.step(t, t in alarms, w0f[t], dec) for t in range(6, 14)], calls

    def test_id(self):
        out, calls = self.run_arm(FC.IdArm("w0f"), {9}, "class:5", "class:7")
        self.assertEqual([k for k, _ in out], ["w6", "w7", "w8", "class:5", "class:7", "class:7", "class:7", "class:7"])
        self.assertEqual([s for _, s in out][3:6], ["id1", "id2", "held"])
        self.assertEqual(calls, [1, 2])
        out, _ = self.run_arm(FC.IdArm("w0f"), {9}, None, None)
        self.assertEqual([k for k, _ in out], [f"w{t}" for t in range(6, 14)])
        out, _ = self.run_arm(FC.IdArm("w0f"), {9}, "class:5", None)
        self.assertEqual([k for k, _ in out][3:6], ["class:5", "w10", "w11"])

    def test_fallbacks(self):
        out, _ = self.run_arm(FC.IdArm("hold"), {9}, None, None)
        self.assertEqual([k for k, _ in out], ["w6", "w7", "w8", "w8", "w8", "w8", "w8", "w8"])
        out, _ = self.run_arm(FC.IdArm("off"), {9}, None, "class:2")
        self.assertEqual([k for k, _ in out], ["w6", "w7", "w8", "bank:OFF", "class:2", "class:2", "class:2", "class:2"])

    def test_wait2_and_realarm(self):
        out, calls = self.run_arm(FC.IdArm("w0f", wait2=True), {9}, "class:5", "class:7")
        self.assertEqual([k for k, _ in out][3:5], ["w9", "class:7"])
        self.assertEqual(calls, [2])
        out, _ = self.run_arm(FC.IdArm("w0f"), {9, 12}, "class:5", None)
        self.assertEqual([s for _, s in out][6:], ["id1", "fallback"])

    def test_bad_fallback(self):
        with self.assertRaises(ValueError):
            FC.IdArm("learner")
        with self.assertRaises(ValueError):
            FC.IdArm("w0f", expire=0)

    def test_idk(self):
        """IDK: the identified key only for blocks a .. a + expire - 1, never bank:OFF; W0F's key otherwise."""
        out, _ = self.run_arm(FC.IdArm("w0f", expire=3, no_off=True), {9}, "class:5", "class:7")
        self.assertEqual([k for k, _ in out], ["w6", "w7", "w8", "class:5", "class:7", "class:7", "w12", "w13"])
        self.assertEqual([s for _, s in out][3:], ["id1", "id2", "held", "keep", "keep"])
        out, _ = self.run_arm(FC.IdArm("w0f", expire=2, no_off=True), {9}, "class:5", "class:7")
        self.assertEqual([k for k, _ in out][3:6], ["class:5", "class:7", "w11"])
        out, _ = self.run_arm(FC.IdArm("w0f", no_off=True), {9}, "bank:OFF", "bank:OFF")
        self.assertEqual([k for k, _ in out], [f"w{t}" for t in range(6, 14)])
        out, _ = self.run_arm(FC.IdArm("w0f", no_off=True), {9}, "bank:OFF", "class:3")
        self.assertEqual([k for k, _ in out][3:], ["w9", "class:3", "class:3", "class:3", "class:3"])
        out, _ = self.run_arm(FC.IdArm("w0f", expire=3, no_off=True), {9, 12}, "class:5", "class:7")
        self.assertEqual([k for k, _ in out][3:], ["class:5", "class:7", "class:7", "class:5", "class:7"])
        out, _ = self.run_arm(FC.IdArm("w0f", expire=3, no_off=True), {9}, None, None)
        self.assertEqual([s for _, s in out][3:], ["fallback"] * 5)

    def test_idk_on_fb1_records(self):
        """Driven by FB1's committed records (W0F keys, alarms, logged decisions), the arms reproduce FB1's ID keys,
        and the IDK arms give the replay keys of fb2_run.replay; the replay's errors equal POSTHOC_FB1."""
        recs = [json.loads(q.read_text(encoding="utf-8")) for q in sorted((PKG.parent / "qshift_fb1" / "results" / "dev" / "records").glob("*.json"))]
        self.assertEqual(len(recs), 72)
        post = json.loads((PKG.parent / "qshift_fb1" / "results" / "POSTHOC_FB1.json").read_text(encoding="utf-8"))
        want = {(v["expire"], v["no_off"]): v["d_by_schedule"] for v in post["variants"]}
        got = {a: {} for a in C.ID_ARMS}
        for r in recs:
            log = {(x["alarm"], x["L"]): x["key"] for x in r["fb1"]["identifications"]}
            arms = {a: FC.IdArm(**v) for a, v in C.ID_ARMS.items()}
            fa = None
            for b in r["blocks"]:
                if b["alarm"]:
                    fa = b["block"]
                for a, arm in arms.items():
                    k, _ = arm.step(b["block"], b["alarm"], b["keys"]["W0F"], lambda L: log[(fa, L)])
                    got[a].setdefault(r["schedule"], []).append(k)
            self.assertEqual([x for x in got["ID"][r["schedule"]][-len(r["blocks"]):]], [b["keys"]["ID"] for b in r["blocks"]])
            for a in ("IDK3", "IDK2", "IDK"):
                self.assertEqual(got[a][r["schedule"]][-len(r["blocks"]):], R.replay(r, a)[0], (a, r["schedule"], r["episode"]))
        for a, h in (("IDK3", 3), ("IDK2", 2), ("IDK", 99)):
            d = {}
            for r in recs:
                d[r["schedule"]] = d.get(r["schedule"], 0) + sum(R.replay(r, a)[1]) - sum(b["errors"]["W0F"] for b in r["blocks"])
            self.assertEqual(d, want[(h, True)], a)

    def test_class_key(self):
        cl = SEL["classes"]
        a = next(c["index"] for c in cl if c["bank"] == "A")
        d = next(c["index"] for c in cl if not c["bank"])
        self.assertEqual(FC.class_key({"accept": True, "class": a}, cl), "bank:A")
        self.assertEqual(FC.class_key({"accept": True, "class": d}, cl), f"class:{d}")
        self.assertEqual(FC.class_key({"accept": True, "class": -1}, cl), "bank:OFF")
        self.assertIsNone(FC.class_key({"accept": False, "class": d}, cl))
        broken = [dict(c, builds=False) for c in cl]
        self.assertIsNone(FC.class_key({"accept": True, "class": d}, broken))

    def test_windows(self):
        """Pre-change rows end before block a - 1; L-block rows are a - 1 .. a - 2 + L."""
        seen = []

        class Fake:
            def sums(self, x):
                seen.append(int(x[0, 0]))
                return np.zeros(3)

            def ask(self, st, k, n, s, nn):
                seen.append(("ask", st, int(n), nn))
                return {"accept": False, "class": 0, "carry": 1.0, "T": 0.0}
        ep = FC.Episode(Fake(), SEL["classes"])
        cnt = [(np.full(120, t), 2000) for t in range(12)]
        dets = [np.full((2000, 120), t) for t in range(12)]
        ep.at_alarm(10, cnt, "bank:B")
        self.assertEqual(ep.pre[1], 12_000)
        self.assertEqual(int(ep.pre[0][0]), sum(range(3, 9)))
        self.assertEqual((ep.pre[2], ep.pre[3]), ("B", 3))
        ep.decision(10, dets[:11], 1)
        ep.decision(10, dets[:12], 2)
        self.assertEqual(seen, [9, ("ask", "B", 12_000, 2000), 9, 10, ("ask", "B", 12_000, 4000)])
        with self.assertRaises(RuntimeError):
            ep.cache.clear()
            ep.decision(10, dets[:9], 1)                                # block 9's rows not there yet
        ep.at_alarm(6, cnt, "learn:x")
        self.assertEqual((ep.pre[1], ep.pre[2], ep.pre[3]), (10_000, "OFF", 0))


class ChildTests(unittest.TestCase):
    def test_matches_frozen_adapt_code(self):
        with get_context("spawn").Pool(1) as pool:
            ok = pool.apply(_child_rule_checks)
        self.assertTrue(all(ok.values()), ok)

    def test_exact_model_naming(self):
        idx = [x["class_index"] for x in SEL["panels"]["U_IN"][:3]]
        with get_context("spawn").Pool(1) as pool:
            res = pool.apply(_child_exact_naming, (idx,))
        for c, r in zip(idx, res):
            self.assertEqual(r["class"], c)
            self.assertTrue(r["accept"], r)
            self.assertEqual(r["carry"], 1.0)

    def test_client_round_trip(self):
        idt = FC.Ident()
        r = idt.ask("A", np.full(120, 360), 12_000, idt.sums(np.zeros((2000, 120), np.uint8)), 2000)
        idt.close()
        self.assertEqual(set(r), {"carry", "class", "T", "accept"})
        self.assertEqual(len(idt.pairs), 2018)


class AnalysisTests(unittest.TestCase):
    def rows(self, d_in=-5, d_out=0, d_near=0, d_bank=0, gap=8, block=3):
        rows = []
        for s, n in C.EPISODES.items():
            for e in range(n):
                d = d_in if s == "U_IN" else d_out if s in C.B2_PANELS else d_near if s == "U_NEAR" else d_bank
                w = 20
                per = {a: [0] * 24 for a in ("W0F", "ORACLE") + A.ID_ARMS}
                per["W0F"][0] = w
                per["ORACLE"][0] = w - gap
                for a in A.ID_ARMS:
                    per[a][0] = w + d
                if d > 0:
                    per["ID"][0], per["ID"][1] = w + d - block, block
                rows.append({"schedule": s, "episode": e, "per_block": per, "errors": {a: sum(v) for a, v in per.items()}})
        return rows

    def test_pass(self):
        c = A.criteria(self.rows(), "ID")
        self.assertTrue(c["ADVANCE"], c)
        self.assertEqual(c["B1"]["share"], 5 / 8)
        self.assertAlmostEqual(c["B1"]["sign_p"], 2 ** -16)

    def test_each_failure(self):
        self.assertFalse(A.criteria(self.rows(d_in=-3), "ID")["B1"]["pass"])          # 3 of 8 < half
        self.assertFalse(A.criteria(self.rows(d_out=13, block=0), "ID")["B2"]["pass"])
        self.assertFalse(A.criteria(self.rows(d_out=1), "ID")["B2"]["pass"])             # pooled > 0
        self.assertFalse(A.criteria(self.rows(d_near=1), "ID")["B3"]["pass"])
        self.assertFalse(A.criteria(self.rows(d_bank=1), "ID")["B4"]["pass"])
        r = self.rows()
        for x in r:
            if x["schedule"] == "U_OUT5" and x["episode"] == 0:
                x["per_block"]["ID"][2] = 25
                x["per_block"]["ID"][3] = -25
        c = A.criteria(r, "ID")["B2"]
        self.assertEqual(c["U_OUT5"]["worst_block"], 25)
        self.assertFalse(c["pass"])

    def test_sign_test(self):
        self.assertAlmostEqual(A.sign_test_p([-1] * 9), 2 ** -9)
        self.assertAlmostEqual(A.sign_test_p([-1] * 12 + [1, 1]), sum(__import__("math").comb(14, i) for i in (12, 13, 14)) / 2 ** 14)
        self.assertEqual(A.sign_test_p([0, 0]), 1.0)

    def test_decide(self):
        ok = {"pass": True}
        p = {"B1": {"pass": False}, "B2": ok, "B3": ok, "B4": ok, "ADVANCE": False}
        alt = {"B1": ok, "B2": ok, "B3": ok, "B4": ok, "ADVANCE": True}
        d = A.decide({"IDK3": p, "ID": alt, "IDK2": p, "IDK": p})
        self.assertEqual((d["alternatives_that_may_be_proposed"], d["line_stops"], d["harm_failure"]), (["ID"], True, False))
        p2 = dict(p, B1=ok, B2={"pass": False})
        d = A.decide({"IDK3": p2, "ID": alt, "IDK2": p, "IDK": p})
        self.assertEqual((d["alternatives_that_may_be_proposed"], d["harm_failure"], d["line_stops"]), ([], True, True))

    def test_expected_keys(self):
        self.assertEqual(A.expected_key("OFF"), "bank:OFF")
        self.assertEqual(A.expected_key("B"), "bank:B")
        self.assertIsNone(A.expected_key("O400"))
        c = SEL["panels"]["U_IN"][0]["class_index"]
        self.assertEqual(A.expected_key("IN00"), f"class:{c}")
        self.assertEqual(A.expected_key("UN"), f"class:{SEL['named_class_index']['UN']}")

    def test_loader_used(self):
        self.assertIn("RK.load_strict(", inspect.getsource(A.analyze))


class TruthInvarianceTests(unittest.TestCase):
    def test_synthetic_invariance_and_causality(self):
        d = Path(tempfile.mkdtemp())
        modes = ("base", "eval", "truth_meta", "future_det", "det7")
        with get_context("spawn").Pool(len(modes)) as pool:
            recs = dict(zip(modes, pool.map(_mini, [(m, str(d / m)) for m in modes])))
        base = recs["base"]
        self.assertTrue(base["fb1"]["identifications"], "the synthetic change must reach the identification")
        for m in ("eval", "truth_meta", "future_det"):
            self.assertEqual(_ids(recs[m], 8), _ids(base, 8), m)
        self.assertEqual(_ids(recs["det7"], 7), _ids(base, 7))          # block 7's rows cannot change block 7's key
        self.assertNotEqual(recs["det7"]["fb1"]["identifications"], base["fb1"]["identifications"])
        for b in base["blocks"]:
            if b["block"] < min(x["alarm"] for x in base["fb1"]["identifications"]):
                self.assertTrue(all(b["keys"][a] == b["keys"]["W0F"] for a in C.ID_ARMS))


class SourceTests(unittest.TestCase):
    def test_no_seal(self):
        for p in list(PKG.glob("*.py")) + list((PKG / "tests").glob("*.py")):
            s = p.read_text(encoding="utf-8")
            for bad in ("open_" "seal", "_SEA" "LED", "re1_" "seal", "re2_" "seal", "HIDDEN_" "COMMITMENT",
                        "R" "6_*", "cf1/" "records", "results/" "cf", "work/" "cf"):
                self.assertNotIn(bad, s, p.name)

    def test_lf_and_no_local_paths(self):
        for p in PKG.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".md", ".json") and "__pycache__" not in p.parts and "work" not in p.parts:
                b = p.read_bytes()
                self.assertNotIn(b"\r\n", b, p.name)
                for bad in (b"C:" + b"\\Users", b"LEN" + b"OVO", b"/c/" + b"Users"):
                    self.assertNotIn(bad, b, p.name)

    def test_no_adapt_import_in_the_episode_process(self):
        for mod in ("split", "stage_b", "adapt2", "ident1"):
            self.assertNotIn(mod, sys.modules)


class SeedTests(unittest.TestCase):
    def test_seeds(self):
        s = json.loads((PKG / "FB2_SEEDS.json").read_text(encoding="utf-8"))
        self.assertEqual(set(s["seeds"]), set(C.all_keys()))
        v = set(s["seeds"].values())
        self.assertEqual(len(v), len(s["seeds"]))
        self.assertLess(max(v), 2 ** 31)
        self.assertIn("outputs/qshift_decoder_bank_v9/DB8_SEEDS.json", s["screened"])
        self.assertIn("outputs/qshift_fb1/FB1_SEEDS.json", s["screened"])
        old = set(json.loads((PKG.parent / "qshift_fb1" / "FB1_SEEDS.json").read_text(encoding="utf-8"))["seeds"].values())
        self.assertFalse(v & old)
        import prepare_fb2
        with get_context("spawn").Pool(1) as pool:
            self.assertFalse(v & pool.apply(prepare_fb2.screened_values))


if __name__ == "__main__":
    unittest.main()
