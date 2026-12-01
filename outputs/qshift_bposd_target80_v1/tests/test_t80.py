"""Tests for the 80% target study's Step D package. No stim sampler call; no real data."""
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
for p in (str(PKG), str(REPO), str(REPO / "dashboard")):
    if p not in sys.path:
        sys.path.insert(0, p)
import t80_contract as K  # noqa: E402
import decoders as D  # noqa: E402
import dev_jobs as J  # noqa: E402
import dev_aggregate as A  # noqa: E402
import prepare_dev_seeds  # noqa: E402
import run_dev  # noqa: E402


class ContractTests(unittest.TestCase):
    def test_conditions_match_the_published_showcase(self):
        import showcase as S
        for c, v in K.CONDITIONS.items():
            P = S.PRESETS[c]
            self.assertEqual((v["family"], v["p"], v["tuned_q_dec"], v["l2s_prior"]),
                             (P["family"], P["p"], P["tuned_q_dec"], P["bposd_prior"]))
        self.assertEqual({k: v for k, v in S.BPOSD.items()}, K.L2S)

    def test_control_matches_the_frozen_robustness_decoder(self):
        sys.path.insert(0, str(REPO / "outputs" / "qshift_d5_robustness_v1"))
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("rob_contract", REPO / "outputs" / "qshift_d5_robustness_v1" / "contract.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.assertEqual(mod.L2, K.L2S)
            self.assertEqual(mod.L2_PRIORS, K.PRIORS)
        finally:
            sys.path.remove(str(REPO / "outputs" / "qshift_d5_robustness_v1"))

    def test_menu_and_jobs(self):
        self.assertEqual(set(K.CANDIDATES), {"K1", "K2", "K3", "K4"})
        self.assertEqual(set(K.EXCLUDED), {"K5"})
        self.assertEqual(len(K.decode_jobs()), 4 * 3 * (1 + 4 * 4))
        self.assertEqual(K.SHOTS, {"dev": 30_000, "rehearse": 300})
        self.assertEqual(4 * 3 * K.SHOTS["dev"], 360_000)


class SeedTests(unittest.TestCase):
    def test_complete_disjoint_and_screened(self):
        s = json.loads((PKG / "DEV_SEEDS.json").read_text(encoding="utf-8"))
        keys = {K.dev_key(c, qi) for c in K.CONDITIONS for qi in range(3)}
        self.assertEqual(set(s["seeds"]), keys)
        self.assertEqual(set(s["rehearsal_seeds"]), keys)
        ev, rh = set(s["seeds"].values()), set(s["rehearsal_seeds"].values())
        self.assertEqual(len(ev | rh), 24)
        self.assertFalse((ev | rh) & prepare_dev_seeds.screened_values())
        self.assertFalse(any(x in f.lower() for f in s["screened"] for x in prepare_dev_seeds.EXCLUDE))


class DecoderTests(unittest.TestCase):
    def test_every_candidate_decodes_and_control_matches_published(self):
        det, y = D.fake_sample("main", 0.02, 30, 11)
        for name in K.CANDIDATES:
            with self.subTest(name):
                pred = D.build("main", name, 0.01)(det)
                self.assertEqual(pred.shape, y.shape)
                self.assertTrue(set(np.unique(pred)) <= {0, 1})
        from outputs.qshift_scalable_decoder_dev_v3_2.ldpc_bposd import LdpcBPOSD
        spec, qb = K.spec("main")
        ref = LdpcBPOSD(D.hyper_dem(spec, 0.01, qb), K.L2S).decode_batch(det)[:, 0]
        self.assertTrue(np.array_equal(D.build("main", "L2s", 0.01)(det), ref))

    def test_guards(self):
        with self.assertRaises(ValueError):
            D.build("main", "L2s", 0.005)
        with self.assertRaises(ValueError):
            D.build("main", "K1", 0.03)


class SelectionTests(unittest.TestCase):
    def data(self, cand_nz, cand_q0=10, l2s_nz=50):
        """Synthetic records: tuned has q0=10 and 100 nonzero errors in every condition."""
        out = {}
        for c in K.CONDITIONS:
            t = {"tuned": [10, 50, 50], "A_nominal": [10, 200, 300],
                 ("L2s", K.CONDITIONS[c]["l2s_prior"]): ([10, l2s_nz // 2, l2s_nz - l2s_nz // 2], [5.0] * 3)}
            for k in K.CANDIDATES:
                for pr in K.PRIORS:
                    nz = cand_nz.get(k, 60) + (0 if pr == 0.005 else 5)
                    t[(k, pr)] = ([cand_q0, nz // 2, nz - nz // 2], [5.0] * 3)
            out[c] = t
        return out

    def test_proceed_and_prior_choice(self):
        r = A.select(self.data({"K3": 10}), {k: 5.0 for k in ("L2s", *K.CANDIDATES)})
        self.assertEqual(r["selected"], "K3")
        self.assertEqual(set(r["selected_priors"].values()), {0.005})
        self.assertAlmostEqual(r["candidates"]["K3"]["overall_reduction"], 0.9)
        self.assertAlmostEqual(r["L2s_overall_reduction"], 0.5)
        self.assertTrue(r["decision"].startswith("PROCEED"))

    def test_stop_without_margin(self):
        r = A.select(self.data({"K1": 46}), {k: 5.0 for k in ("L2s", *K.CANDIDATES)})
        self.assertEqual(r["selected"], "K1")
        self.assertTrue(r["decision"].startswith("STOP: NO MEANINGFUL"))

    def test_guard_and_cost_make_candidates_ineligible(self):
        r = A.select(self.data({"K3": 10}, cand_q0=12), {k: 5.0 for k in ("L2s", *K.CANDIDATES)})
        self.assertIsNone(r["selected"])
        self.assertEqual(r["decision"], "STOP: NO ELIGIBLE CANDIDATE")
        cost = {k: 5.0 for k in ("L2s", *K.CANDIDATES)} | {"K3": 30.0}
        r = A.select(self.data({"K3": 10, "K2": 20}), cost)
        self.assertEqual(r["selected"], "K2")

    def test_over_cap_candidates_are_skipped(self):
        cost = {"L2s": 15.8, "K1": 16.0, "K2": 46.4, "K3": 46.5, "K4": 21.0}
        self.assertEqual(K.over_cap(cost), ("K2", "K3"))
        self.assertEqual(len(K.decode_jobs(("K2", "K3"))), 4 * 3 * (1 + 2 * 4))
        data = self.data({"K3": 10, "K4": 30})
        for c in data:
            for key in [k for k in data[c] if isinstance(k, tuple) and k[0] in ("K2", "K3")]:
                del data[c][key]
        r = A.select(data, cost)
        self.assertFalse(r["candidates"]["K3"]["run"])
        self.assertFalse(r["candidates"]["K3"]["eligible"])
        self.assertEqual(r["selected"], "K4")

    def test_tie_goes_to_cheaper(self):
        cost = {k: 5.0 for k in ("L2s", *K.CANDIDATES)} | {"K1": 9.0, "K2": 4.0}
        r = A.select(self.data({"K1": 10, "K2": 10}), cost)
        self.assertEqual(r["selected"], "K2")


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_dev_mode_refuses_without_authorization(self):
        self.assertFalse((PKG / "DEV_AUTHORIZATION.json").exists())
        with self.assertRaises(SystemExit):
            run_dev.run("dev")
        with self.assertRaises(SystemExit):
            J.sample("dev", "main", 0, self.tmp / "dev")

    def test_fake_pipeline_end_to_end_deterministic(self):
        sel = []
        for tag in ("a", "b"):
            base = self.tmp / tag
            run_dev.run("fake", base, shots=40)
            r = A.aggregate("fake", base, cost={k: 1.0 for k in ("L2s", *K.CANDIDATES)})
            r.pop("measured_ms_per_shot")  # wall-clock timings legitimately differ between runs
            sel.append(r)
        self.assertEqual(json.dumps(sel[0], sort_keys=True, default=str), json.dumps(sel[1], sort_keys=True, default=str))
        self.assertEqual(sel[0]["label"], A.LABELS["fake"])
        base = self.tmp / "a"
        with self.assertRaises(SystemExit):
            J.sample("fake", "main", 0, base, 40)
        with self.assertRaises(SystemExit):
            J.decode("fake", "main", 0, "K1", 0.01, base)
        path = base / "main_q1_shots.npz"
        raw = path.read_bytes()
        rec = base / "json" / "main_q1_K2_0.0100.json"
        rec_raw = rec.read_bytes()
        rec.unlink()
        try:
            path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            with self.assertRaises(RuntimeError):
                J.decode("fake", "main", 1, "K2", 0.01, base)
        finally:
            path.write_bytes(raw)
            rec.write_bytes(rec_raw)
        bits = base / "main_q2_K3_0.0050_errbits.npz"
        keep = bits.read_bytes()
        try:
            np.savez_compressed(bits, err=np.packbits(np.ones(40, dtype=bool)))
            with self.assertRaises(RuntimeError):
                A.load("fake", base)
        finally:
            bits.write_bytes(keep)


if __name__ == "__main__":
    unittest.main()
