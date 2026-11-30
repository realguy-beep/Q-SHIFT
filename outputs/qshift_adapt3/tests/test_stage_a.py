"""Stage A checks on toy features (F0), bank classes and random data. No distance of any OUT class is computed."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stage_a as T  # noqa: E402
from stage_a import A1, C, Q, R, S  # noqa: E402

FEATS = R.features("F0")
BASE = A1.base_at(FEATS, 1.0)
SIGNS = [Q.burst_signs(v, FEATS) for v in R.bank_signatures().values()]
# truths: OFF and the bank classes off the q grid, so every answer is nonzero
MUX = np.array([Q.model_mean(BASE, B, q) for B in SIGNS for q in (0.0078, 0.0133)]).T
ALL = np.ones((len(SIGNS) + 1, MUX.shape[1]), bool)


def table():
    return T.table(BASE, SIGNS, MUX, ALL)[0]


def check_table():
    t = table()
    T.check_pairs(BASE, SIGNS, MUX, t, ALL, np.random.default_rng(1), 40)
    lam, pos = T.smallest(t)
    for x in range(MUX.shape[1]):
        assert T.brute_smallest(t, x) == lam[x]
        c, j = divmod(int(pos[x]), len(T.QC))
        assert c == x // 2 + 1
        near = int(np.abs(np.array(T.QC) - (0.0078, 0.0133)[x % 2]).argmin())
        assert j == near, (x, j, near)


class Tests(unittest.TestCase):
    def test_table(self):
        check_table()

    def test_covariance_is_the_exact_model(self):
        T.check_cov(FEATS)

    def test_zero(self):
        T.check_zero(BASE, SIGNS, np.random.default_rng(0))
        mux = Q.model_mean(BASE, SIGNS[1], T.QC[4])[:, None]
        t = T.table(BASE, SIGNS, mux, ALL[:, :1])[0]
        assert t[2, 4, 0] == 0 and T.smallest(t)[0][0] == 0

    def test_nearest_contains_the_truth(self):
        p = T.nearest(BASE, SIGNS, MUX, k=1)
        for x in range(MUX.shape[1]):
            assert list(np.flatnonzero(p[:, x])) == [x // 2 + 1]
        assert T.nearest(BASE, SIGNS, MUX, k=3).sum() == 3 * MUX.shape[1]

    def test_accept(self):
        assert abs(T.accept(0.0, 2138) - 0.99) < 1e-6
        v = T.accept(np.array([0., 100., 300., 600.]), 2138)
        assert (np.diff(v) < 0).all()
        z = np.random.default_rng(3)
        x = (z.normal(size=(20000, 50)) + np.r_[np.sqrt(30), np.zeros(49)]) ** 2
        assert abs((x.sum(1) < T.chi2.ppf(0.99, 50)).mean() - T.accept(30.0, 50)) < 0.015

    def test_labels(self):
        assert [T.label(k, 400) for k in (400, 360, 359, 200, 199)] == ["GO", "GO", "PARTIAL", "PARTIAL", "NO-GO"]

    def test_lists(self):
        xs = T.outside()
        assert len(T.weight5()) == 1196 and len({x[2] for x in xs}) == 1164
        one = S.single_signatures()
        low = S.classes(4)[0]
        for g, sup, s in xs:
            assert S.signature(sup, one)[0] == s
            assert (g == "OUT5") == (len(sup) == 5) and (g == "OUT5") == (s not in low)
        sp = S.split()
        assert all(sp[s] == "DESIGN" for g, _, s in xs if g == "OUT4")

    def test_grid(self):
        assert len(T.QC) == 13 and T.QC[0] == 0.005 and T.QC[4] == 0.01 and T.QC[-1] == 0.02

    def test_sampling_is_blocked(self):
        c = R.S.m.build_base_circuit(S.SPEC)
        with self.assertRaises(AssertionError):
            c.compile_detector_sampler()


class Broken(unittest.TestCase):
    def fails(self, f, *p):
        with p[0] if p else mock.MagicMock():
            with self.assertRaises((AssertionError, RuntimeError)):
                f()

    def test_off_covariance_instead_of_own(self):
        self.fails(check_table, mock.patch.object(T, "own_cov", lambda base, G, B, q: Q.model_cov(base)))
        self.fails(lambda: T.check_cov(FEATS), mock.patch.object(T, "own_cov", lambda base, G, B, q: Q.model_cov(base)))

    def test_max_for_min(self):
        def bad(t):
            f = t.reshape(-1, t.shape[2])
            i = np.where(np.isinf(f), -1, f).argmax(axis=0)
            return f[i, np.arange(f.shape[1])], i
        self.fails(check_table, mock.patch.object(T, "smallest", bad))

    def test_one_q_dropped(self):
        def bad(t):
            u = t.copy()
            u[:, 7] = np.inf                                  # 0.01375, the nearest to 0.0133
            return _real(u)
        _real = T.smallest
        self.fails(check_table, mock.patch.object(T, "smallest", bad))

    def test_wrong_solver(self):
        real = T.dist
        self.fails(check_table, mock.patch.object(T, "dist", lambda K, D: (real(K, D)[0] * (1 + 1e-6), 0)))


if __name__ == "__main__":
    unittest.main()
