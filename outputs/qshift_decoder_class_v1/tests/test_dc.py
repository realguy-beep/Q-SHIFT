"""Tests for the decoder-class study's Step D' package. Run in the belief-matching environment. No stim sampler call."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PKG = Path(__file__).resolve().parents[1]
REPO = PKG.parents[1]
for p in (str(PKG), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)
import dc_contract as K  # noqa: E402
import dc_decoders as D  # noqa: E402
import dc_jobs as J  # noqa: E402
import dc_aggregate as A  # noqa: E402
import dc_run  # noqa: E402
import decoders as TD  # noqa: E402
import run_dev as T80RUN  # noqa: E402


class ContractTests(unittest.TestCase):
    def test_conditions_and_guard_are_target80s(self):
        import t80_contract as T
        self.assertIs(K.CONDITIONS, T.CONDITIONS)
        self.assertEqual((K.QS, K.PRIORS, K.GUARD_FACTOR), (T.QS, T.PRIORS, 1.10))
        self.assertEqual((K.COST_CAP_MS, K.STOP_MARGIN, K.TARGET), (60.0, 0.03, 0.65))

    def test_menu_jobs_and_pinned_inputs(self):
        self.assertEqual(set(K.CANDIDATES), {"B1", "B2"})
        self.assertEqual(K.VOTE, {"V1": ("tuned", "K4", "B1")})
        self.assertEqual(len(K.decode_jobs()), 12 * (1 + 2 * 4))
        self.assertEqual({c: K.k4_prior(c) for c in K.CONDITIONS},
                         {"main": 0.0025, "P2": 0.005, "P4": 0.01, "F2": 0.005})
        self.assertAlmostEqual(K.t80_cost()["K4"], 21.0434, places=3)

    def test_environment_check_passed(self):
        env = json.loads((PKG / "ENV_CHECK.json").read_text(encoding="utf-8"))
        self.assertTrue(env["all_equal"])
        self.assertEqual(len(env["rows"]), 12 * 3)
        self.assertEqual((env["versions"]["stim"], env["versions"]["pymatching"], env["versions"]["ldpc"]),
                         ("1.16.0", "2.4.0", "2.4.1"))


class DecoderTests(unittest.TestCase):
    def test_candidates_decode_and_grid_is_enforced(self):
        det, y = TD.fake_sample("main", 0.02, 40, 7)
        for name in K.CANDIDATES:
            p = D.build("main", name, 0.01)(det)
            self.assertEqual(p.shape, y.shape)
            self.assertTrue(set(np.unique(p)) <= {0, 1})
        with self.assertRaises(ValueError):
            D.build("main", "B1", 0.03)

    def test_vote_is_majority(self):
        a, b, c = (np.array(v, dtype=bool) for v in ([1, 1, 0, 0], [1, 0, 1, 0], [0, 1, 1, 0]))
        self.assertEqual(D.vote(a, b, c).tolist(), [True, True, True, False])
        with self.assertRaises(ValueError):
            D.vote(a, b)


def synthetic(tuned=(20, 40, 40), l2s=(10, 15, 15), k4=(10, 15, 15), b=None, n=200):
    """Synthetic records: bits set at the first k positions, so the vote is the median count."""
    b = b or {}
    first = lambda k: np.arange(n) < k  # noqa: E731
    data = {}
    for c in K.CONDITIONS:
        t = {"tuned": list(tuned), "L2s": list(l2s), "K4": list(k4), "tuned_ms": [0.1] * 3, "bits": {}}
        for qi in range(3):
            t["bits"][(qi, "tuned")] = first(tuned[qi])
            t["bits"][(qi, "K4")] = first(k4[qi])
        for name in K.CANDIDATES:
            for pr in K.PRIORS:
                e = list(b.get((c, name, pr), b.get((name, pr), (10, 15, 15))))
                t[(name, pr)] = (e, [1.0] * 3)
                for qi in range(3):
                    t["bits"][(qi, name, pr)] = first(e[qi])
        data[c] = t
    return data


COST = {"B1": 2.0, "B2": 3.0, "V1": 25.0, "tuned": 0.1}


class SelectionTests(unittest.TestCase):
    def test_proceed_and_prior_choice(self):
        res = A.select(synthetic(b={("B2", 0.005): (10, 5, 5)}), COST)
        self.assertEqual(res["selected"], "B2")
        self.assertTrue(res["decision"].startswith("PROCEED"))
        self.assertEqual(res["conditions"]["main"]["candidates"]["B2"]["prior"], 0.005)

    def test_stop_without_margin(self):
        res = A.select(synthetic(b={("B1", 0.0025): (10, 14, 14)}), COST)
        self.assertEqual(res["decision"], "STOP: NO MEANINGFUL IMPROVEMENT")

    def test_guard_and_cost_make_candidates_ineligible(self):
        b = {("B1", p): (30, 2, 2) for p in K.PRIORS}  # q=0 errors 30 > 1.1 x 20 at every prior
        res = A.select(synthetic(b=b), {**COST, "B2": 61.0})
        self.assertFalse(res["candidates"]["B1"]["eligible"])
        self.assertEqual(len(res["candidates"]["B1"]["guard_failed_in"]), 4)
        self.assertFalse(res["candidates"]["B2"]["eligible"])

    def test_vote_uses_b1_selected_prior_and_its_own_guard(self):
        b = {("B1", 0.01): (10, 4, 4)}
        res = A.select(synthetic(k4=(10, 6, 6), b=b), COST)
        v = res["conditions"]["P2"]["candidates"]["V1"]
        self.assertEqual(v["members"]["B1"], 0.01)
        self.assertEqual(v["errors_by_q"], [10, 6, 6])  # median of (tuned, K4, B1) counts
        res = A.select(synthetic(tuned=(5, 40, 40), k4=(30, 6, 6), b={("B1", p): (30, 4, 4) for p in K.PRIORS}), COST)
        self.assertTrue(res["conditions"]["main"]["candidates"]["V1"]["guard_failed"])

    def test_tie_goes_to_cheaper(self):
        res = A.select(synthetic(b={("B1", 0.0025): (10, 5, 5), ("B2", 0.0025): (10, 5, 5)}),
                       {**COST, "V1": 99.0})
        self.assertEqual(res["selected"], "B1")


class PipelineTests(unittest.TestCase):
    def test_dev_mode_refuses_without_authorization(self):
        if (PKG / "DEV_AUTHORIZATION.json").exists():
            self.skipTest("authorized")
        with self.assertRaises(SystemExit):
            J.decode("dev", "main", 0, "B1", 0.01)
        with self.assertRaises(SystemExit):
            dc_run.run("dev")

    def test_fake_pipeline_end_to_end_deterministic(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "t80"
            T80RUN.run("fake", base=src, shots=60)
            runs = []
            for i in range(2):
                base = tmp / f"dc{i}"
                dc_run.run("fake", base=base, src=src)
                r = A.aggregate("fake", base=base, src=src)
                r.pop("measured_ms_per_shot")
                for v in r["candidates"].values():
                    v.pop("ms_per_shot")
                runs.append(r)
            self.assertEqual(runs[0], runs[1])
            self.assertEqual(set(runs[0]["candidates"]), {"B1", "B2", "V1"})
            with self.assertRaises(SystemExit):  # write-once
                J.decode("fake", "main", 0, "B1", 0.01, base=tmp / "dc0", src=src)
            eb = tmp / "dc0" / "main_q1_B1_0.0100_errbits.npz"
            good = eb.read_bytes()
            with np.load(eb) as z:
                flipped = np.unpackbits(z["err"])
            flipped[0] ^= 1
            np.savez_compressed(eb, err=np.packbits(flipped))
            with self.assertRaises(RuntimeError):  # error-bit tamper
                A.load("fake", base=tmp / "dc0", src=src)
            eb.write_bytes(good)
            arch = src / "main_q1_shots.npz"
            arch.write_bytes(arch.read_bytes() + b"x")
            with self.assertRaises(RuntimeError):  # source shot-archive tamper
                A.load("fake", base=tmp / "dc0", src=src)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
