"""Decoder showcase tests. The published numbers are checked against the frozen studies' saved per-root tables;
the live path runs one tiny demo (a few hundred fresh shots) and the API with a stub runner."""
from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parent
for p in (str(REPO), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import showcase as S  # noqa: E402

ARM_COLUMNS = {"standard": "A_nominal_errors", "tuned": "Astar_errors", "bposd": "L2s_errors"}


def totals(preset):
    src = REPO / S.PRESETS[preset]["source"] / "results_v1" / "paired_roots.csv"
    out = {a: [0, 0, 0] for a in S.ARMS}
    shots = [0, 0, 0]
    with open(src, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if "cond" in row and row["cond"] != preset:
                continue
            qi = S.QS.index(float(row["q"]))
            shots[qi] += int(row["shots"])
            for a, col in ARM_COLUMNS.items():
                out[a][qi] += int(row[col])
    return out, shots


class PublishedTests(unittest.TestCase):
    def test_published_counts_match_the_frozen_tables(self):
        for preset in S.PRESETS:
            with self.subTest(preset):
                got, shots = totals(preset)
                self.assertEqual(shots, [200_016] * 3)
                self.assertEqual(got, S.PRESETS[preset]["published"]["errors"])

    def test_published_view(self):
        v = S.published("main")
        self.assertEqual(v["kind"], "published")
        self.assertEqual([r["q"] for r in v["by_q"]], list(S.QS))
        r = v["by_q"][2]["arms"]["bposd"]
        self.assertEqual(r["errors"], 123)
        self.assertLess(r["ci"][0], r["rate"])
        self.assertLess(r["rate"], r["ci"][1])

    def test_wilson(self):
        lo, hi = S.wilson(10, 1000)
        self.assertAlmostEqual(lo, 0.00544, places=4)
        self.assertAlmostEqual(hi, 0.01831, places=4)
        self.assertEqual(S.wilson(0, 0), [0.0, 1.0])


class DemoTests(unittest.TestCase):
    def test_validate(self):
        for bad in (("nope", 0.02, 1000), ("main", 0.03, 1000), ("main", 0.02, 50), ("main", 0.02, S.MAX_SHOTS + 1),
                    ("main", 0.02, 1000.0)):
            with self.subTest(bad), self.assertRaises(ValueError):
                S.validate(*bad)

    def test_tiny_demo_run(self):
        """A 300-shot demo with a fixed seed: same shots for all three arms, deterministic, labelled demo."""
        a = S.run_demo("main", 0.02, 300, seed=12345)
        b = S.run_demo("main", 0.02, 300, seed=12345)
        self.assertEqual(a["kind"], "demo")
        self.assertIn("not research evidence", a["label"])
        self.assertEqual({k: v["errors"] for k, v in a["arms"].items()}, {k: v["errors"] for k, v in b["arms"].items()})
        self.assertEqual(set(a["arms"]), set(S.ARMS))
        self.assertTrue(all(0 <= v["errors"] <= 300 for v in a["arms"].values()))

    def test_broken_worker_pool_falls_back_and_resets(self):
        """A crashed BP+OSD worker must not break every later run: decode in-process and drop the pool."""
        from concurrent.futures.process import BrokenProcessPool
        from unittest import mock
        import numpy as np

        class Broken:
            def map(self, *a):
                raise BrokenProcessPool("worker died")

        det = np.zeros((2000, 4), dtype=np.uint8)
        fake = (None, {"bposd": lambda d: np.ones(len(d), dtype=np.uint8)})
        with mock.patch.object(S, "_POOL", Broken()), mock.patch.object(S, "decoders", return_value=fake), \
                mock.patch("os.cpu_count", return_value=4):
            out = S._bposd_parallel("main", 0.02, det)
            self.assertIsNone(S._POOL)
        self.assertEqual(out.tolist(), [1] * 2000)


class ApiTests(unittest.TestCase):
    def test_routes(self):
        from fastapi.testclient import TestClient

        import app as A

        class Stub:
            def __init__(self):
                self.started = []

            def start(self, preset, q, shots):
                S.validate(preset, q, shots)
                if self.started:
                    raise RuntimeError("a demo run is already running")
                self.started.append((preset, q, shots))
                return {"id": "x", "state": "running"}

            def snapshot(self):
                return {"job": None, "tally": []}
        keep = A.demo_runner
        A.demo_runner = Stub()
        try:
            c = TestClient(A.app, client=("127.0.0.1", 50000))
            info = c.get("/api/showcase").json()
            self.assertEqual(set(info["presets"]), set(S.PRESETS))
            self.assertEqual(info["published"]["main"]["by_q"][1]["arms"]["tuned"]["errors"], 387)
            self.assertEqual(c.get("/showcase").status_code, 200)
            self.assertEqual(c.post("/api/showcase/run", json={"preset": "main", "q": 0.02, "shots": 5}).status_code, 400)
            self.assertEqual(c.post("/api/showcase/run", json={"preset": "P4", "q": 0.01, "shots": 2000}).status_code, 202)
            self.assertEqual(c.post("/api/showcase/run", json={"preset": "P4", "q": 0.01, "shots": 2000}).status_code, 409)
        finally:
            A.demo_runner = keep



class FrozenHashTests(unittest.TestCase):
    def test_line_endings_only(self):
        """The prepared protocol check accepts the same content with LF or CRLF endings, and nothing else."""
        import hashlib
        import tempfile

        from structured_training import matches_frozen_hash
        CR, LF = bytes([13]), bytes([10])
        crlf = (CR + LF).join([b"{", b' "a": 1', b"}", b""])
        expected = hashlib.sha256(crlf).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.json"
            for body, ok in ((crlf, True), (crlf.replace(CR + LF, LF), True), (LF.join([b"{", b' "a": 2', b"}", b""]), False)):
                f.write_bytes(body)
                with self.subTest(body=body):
                    self.assertEqual(matches_frozen_hash(f, expected), ok)


if __name__ == "__main__":
    unittest.main()
