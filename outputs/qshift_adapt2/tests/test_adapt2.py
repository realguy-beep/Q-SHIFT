"""ADAPT2 checks without sampling from any circuit: random bits, exact model means of the bank states, and fake runs."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import adapt2 as A  # noqa: E402,I001
import features as FT  # noqa: E402
import model as R  # noqa: E402
from model import C, Q, S  # noqa: E402

BANK = [("SEEN", len(C.support(s)), tuple(C.support(s)), v) for s, v in R.bank_signatures().items()]


def check_sums():
    rng = np.random.default_rng(1)
    x = rng.random((300, 9)) < 0.3
    pr = [[0, 1], [2, 7], [3, 8], [1, 5]]
    s = FT.sums(x, pr)
    want = [x[:, i].sum() for i in range(9)] + [(x[:, a] ^ x[:, b]).sum() for a, b in pr]
    assert s.tolist() == [int(v) for v in want]
    z = FT.means(s, 300)
    assert abs(z[9] - np.mean((1 - 2.0 * x[:, 0]) * (1 - 2.0 * x[:, 1]))) < 1e-12


def rule(fam="F0"):
    return A.Rule(fam, BANK)


def exact_z(rule_fam, i, g, q):
    feats = R.features(rule_fam)
    return Q.model_mean(A.A1.base_at(feats, g), Q.burst_signs(BANK[i][3], feats), q)


_R = {}


def cached(fam):
    if fam not in _R:
        _R[fam] = rule(fam)
    return _R[fam]


def check_classify():
    for fam in A.FAMS:
        rl = cached(fam)
        for i in range(4):
            for g, q in ((1.0, 0.01), (0.95, 0.02), (1.1, 0.005)):
                c, v = rl.classify(exact_z(fam, i, g, q), g, 2000)
                assert c == i and abs(v) < 1e-6, (fam, i, g, q, c, v)
        z = Q.model_mean(A.A1.base_at(R.features(fam), 1.05))
        assert rl.classify(z, 1.05, 2000)[0] == -1
        rng = np.random.default_rng(4)
        for _ in range(10):
            z = rl.off0 + rng.normal(size=rl.k) * 0.01
            for g in (0.9, 1.0):
                a, b = rl.classify(z, g, 4000), A.slow_classify(rl, z, g, 4000)
                assert a[0] == b[0] and abs(a[1] - b[1]) < 1e-8 * max(1, abs(b[1]))


def check_table():
    res = []
    key = lambda c, v: {f"{f}/L{L}": [c, v] for f in A.FAMS for L in A.LS}  # noqa: E731
    base = dict(weight=3, f=A.TRUE_F[0], q=A.TRUE_Q[0], carry=1.0)
    res += [{"name": "c", "group": "CAL", "truth": 0, **base, **key(0, float(i))} for i in range(1, 416)]
    # threshold = 412th of 415 = 412
    res += [{"name": "i", "group": "IN", "truth": 5, **base, **key(5, 412.0)}] * 400        # right, accepted (boundary)
    res += [{"name": "i", "group": "IN", "truth": 5, **base, **key(5, 412.5)}] * 10         # right, rejected
    res += [{"name": "i", "group": "IN", "truth": 5, **base, **key(6, 1.0)}] * 8            # wrong, accepted
    res += [{"name": "o", "group": "OUT", "truth": -2, **base, **key(3, 500.0)}] * 750 + [{"name": "o", "group": "OUT", "truth": -2, **base, **key(-1, 1.0)}] * 14
    res += [{"name": "n", "group": "NULL", "truth": -1, **base, **key(-1, 1.0)}] * 199 + [{"name": "n", "group": "NULL", "truth": -1, **base, **key(2, 1.0)}]
    t = A.table(res)["F1/L1"]
    assert t["tau"] == 412.0
    assert (t["IN"]["right"], t["IN"]["wrong"], t["IN"]["rejected"]) == (400, 8, 10)
    assert (t["OUT"]["accepted"], t["OUT"]["accepted_as_OFF"], t["NULL"]["wrong_accepted"]) == (14, 14, 1)
    assert t["pass"] == {"C1": True, "C2": False, "C3": True, "C4": True}, t
    return t


class Checks(unittest.TestCase):
    def test_no_sampling_here(self):
        with self.assertRaises(AssertionError):
            A.m.build_base_circuit(S.SPEC).compile_detector_sampler()

    def test_sums(self):
        check_sums()

    def test_classify(self):
        check_classify()

    def test_table(self):
        check_table()

    def test_bounds(self):
        from scipy.stats import binom
        for n in (20, 418):
            for k in (0, 1, n // 2, n - 1, n):
                lo, hi = A.cp(k, n, "lower"), A.cp(k, n, "upper")
                if k:
                    self.assertAlmostEqual(binom.sf(k - 1, n, lo), 0.05, places=6)
                if k < n:
                    self.assertAlmostEqual(binom.cdf(k, n, hi), 0.05, places=6)
        self.assertEqual((A.cp(0, 10, "lower"), A.cp(10, 10, "upper")), (0.0, 1.0))

    def test_carry(self):
        c = A.Carry()
        for g in A.CARRY:
            k = np.round(c.rate[g] * 1_200_000)
            self.assertEqual(c.pick(k / 100, A.PRE), g)
        self.assertIn(c.pick(c.rate[1.0] * A.PRE * 1.02, A.PRE), (1.0, 1.05))

    def test_samples(self):
        rows = A.samples()
        sp, x09 = S.split(), A.A1.x09_signature()
        self.assertFalse(any(r[3] is not None and sp[r[3]] == "HELD" for r in rows))
        self.assertFalse(any(r[3] == x09 for r in rows))
        self.assertEqual(len({r[0] for r in rows}), len(rows))
        self.assertTrue(all(2 ** 32 <= A.seed(r[0], p) < 2 ** 62 for r in rows for p in ("pre", "post")))
        self.assertTrue(all(r[4] in A.TRUE_F and r[5] in A.TRUE_Q for r in rows if r[1] != "NULL"))
        outside = {x[3] for x in A.A1.classes_in()}
        self.assertFalse(any(r[3] in outside for r in rows if r[1] == "OUT"))
        self.assertTrue(all(r[3] in outside for r in rows if r[1] in ("IN", "CAL")))

    def test_circuit_text(self):
        t = A.circuit_text(C.support("B"), 0.94, 0.013)
        self.assertIn("E(0.013)", t)
        self.assertIn("PAULI_CHANNEL_2", t)
        self.assertNotEqual(t, A.circuit_text(C.support("B"), 1.03, 0.013))

    def test_child_refuses(self):
        head = json.dumps({"pairs": [[0, 1]], "freeze": "x" * 64, "fake": False}) + "\n"
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        for e in ({}, {"ADAPT2_APPROVED": ""}, {"ADAPT2_APPROVED": "y" * 64}):
            p = subprocess.run([sys.executable, "-B", str(PKG / "sampler_child.py")], input=head, capture_output=True, text=True,
                               env={**env, **e}, cwd=PKG)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("not approved", p.stderr)
        p = subprocess.run([sys.executable, "-B", str(PKG / "sampler_child.py")], capture_output=True, text=True, env=env, cwd=PKG,
                           input=json.dumps({"pairs": [[0, 1]], "freeze": "", "fake": True}) + "\n" +
                           json.dumps({"id": "a", "part": "pre", "circuit": "", "seed": 5, "shots": 4, "cuts": [4]}) + "\n")
        self.assertIn("seed out of range", p.stderr)

    def test_run_needs_the_hash(self):
        with mock.patch.object(A.limits, "enforce"), mock.patch.object(A, "verify", lambda: {"freeze_sha256": "a" * 64}), \
                tempfile.TemporaryDirectory() as t:
            for bad in ("", "b" * 64):
                with self.assertRaises(SystemExit):
                    A.run(Path(t) / "r", bad)
            self.assertFalse((Path(t) / "r").exists())

    def test_fake_run_journal_and_loading(self):
        rows = [r for r in A.samples() if r[1] == "NULL"][:3]
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            A.draw(d, rows, "", {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, fake=True)
            with self.assertRaises(SystemExit):
                A.load(d, rows)                                       # no DONE.json
            (d / "DONE.json").write_text("{}")
            data = A.load(d, rows)
            self.assertEqual(len(data), 6)
            self.assertEqual(len(data[rows[0][0], "post"]), 2)
            with self.assertRaises(FileExistsError):
                A.draw(d, rows, "", dict(os.environ), fake=True)      # a run folder is never reused
            good = {n: (d / n).read_text() for n in ("journal.jsonl", "stats.jsonl")}
            lines = good["journal.jsonl"].splitlines()
            stats = good["stats.jsonl"].splitlines()
            bad_seed = json.dumps({**json.loads(lines[0]), "seed": 2 ** 33}, sort_keys=True)
            broken = [("journal.jsonl", lines[:-1]), ("journal.jsonl", [bad_seed, *lines[1:]]), ("journal.jsonl", lines + lines[:2]),
                      ("journal.jsonl", [lines[1], lines[0], *lines[2:]]), ("stats.jsonl", stats[:-1]),
                      ("stats.jsonl", [stats[1], stats[0], *stats[2:]]),
                      ("stats.jsonl", [json.dumps({**json.loads(stats[0]), "rows_sha256": "0"}), *stats[1:]])]
            for name, ls in broken:
                (d / name).write_text("\n".join(ls) + "\n", newline="\n")
                with self.subTest(name), self.assertRaises(RuntimeError):
                    A.load(d, rows)
                (d / name).write_text(good[name], newline="\n")
            A.load(d, rows)

    def test_child_failure_is_not_retried(self):
        rows = [r for r in A.samples() if r[1] == "NULL"][:2]
        with tempfile.TemporaryDirectory() as t, mock.patch.object(A, "seed", lambda *a: 5):
            with self.assertRaises(RuntimeError):
                A.draw(Path(t), rows, "", dict(os.environ), fake=True)
            jn = (Path(t) / "journal.jsonl").read_text().splitlines()
            self.assertEqual(len(jn), 1)                              # one intent, no confirmation
            self.assertFalse((Path(t) / "DONE.json").exists())

    def test_end_to_end_on_random_bits(self):
        """Scoring, calibration and tables on fake rows for every group (F0 and F1), with the bank as the catalogue."""
        rows = [("CAL-%d" % i, "CAL", BANK[i % 4][2], BANK[i % 4][3], 0.94, 0.01) for i in range(120)]
        rows += [("IN-%d" % i, "IN", BANK[i % 4][2], BANK[i % 4][3], 0.98, 0.01) for i in range(3)]
        rows += [("OUT-0", "OUT", (1, 2, 3, 4), frozenset([(0, 0)]), 1.03, 0.01), ("NULL-0", "NULL", None, None, 1.03, 0.01)]
        rng = np.random.default_rng(2)
        pr = A.pairs()
        data = {}
        for r in rows:
            data[r[0], "pre"] = [FT.sums(rng.random((500, 120)) < 0.03, pr)]
            x = rng.random((4000, 120)) < 0.03
            data[r[0], "post"] = [FT.sums(x[:2000], pr), FT.sums(x, pr)]
        res = A.score_all(rows, data, {f: cached(f) for f in A.FAMS}, A.Carry(), BANK)
        self.assertEqual([e["truth"] for e in res[-2:]], [-2, -1])
        t = A.table(res)
        self.assertEqual(set(A.reading(t)), {"IN_SUPPORTED", "OPEN_SET_SUPPORTED", "supports_fast_identification", "carry"})
        json.dumps([res, t], default=float)

    def test_broken_versions_fail(self):
        real_sums, real_means, real_classify, real_thr = FT.sums, FT.means, A.Rule.classify, A.threshold

        def off_by_sign(self, z, g, n):
            return real_classify(self, -z, g, n)

        def no_offset(self, z, g, n):
            c, v = real_classify(self, z + 0.01, g, n)
            return c, v
        for nm, obj, attr, fn, chk in (
                ("co-firing used for parity", FT, "sums", lambda r, p: real_sums(r, p) * 0 + 1, check_sums),
                ("mean sign", FT, "means", lambda s, n: -real_means(s, n), check_sums),
                ("z negated", A.Rule, "classify", off_by_sign, check_classify),
                ("z shifted", A.Rule, "classify", no_offset, check_classify),
                ("threshold is the maximum", A, "threshold", lambda v: float(np.max(v)), check_table),
                ("threshold is the median", A, "threshold", lambda v: float(np.median(v)), check_table)):
            chk()
            with self.subTest(nm), mock.patch.object(obj, attr, fn), self.assertRaises(AssertionError):
                chk()

    def test_source(self):
        for p in PKG.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                b = p.read_bytes()
                self.assertNotIn(b"\r\n", b, p.name)
                for bad in (b"C:" + b"\\Users", b"LEN" + b"OVO"):
                    self.assertNotIn(bad, b)


if __name__ == "__main__":
    unittest.main()
