"""ADAPT1 section 6 checks that need no index of an unknown class. Toys, random models and the bank states only."""
from __future__ import annotations

import itertools
import math
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import adapt1 as A  # noqa: E402,I001
import index1 as X  # noqa: E402
from model import C, M, Q, S  # noqa: E402
import model as R  # noqa: E402

FEATS3 = [(0,), (1,), (2,), (0, 1), (0, 2), (1, 2)]
BASE3 = [((0,), 0.10), ((1,), 0.12), ((2,), 0.08), ((0, 1), 0.05), ((1, 2), 0.05)]
BURST3 = {0: ((0, 1), 0.25), 1: ((1, 2), 0.25), 2: ((0, 2), 0.25)}


def pmf3(extra=None):
    ers = BASE3 + ([extra] if extra else [])
    out = dict.fromkeys(itertools.product((0, 1), repeat=3), 0.0)
    for bits in itertools.product((0, 1), repeat=len(ers)):
        p, s = 1.0, [0, 0, 0]
        for b, (d, q) in zip(bits, ers):
            p *= q if b else 1 - q
            if b:
                for i in d:
                    s[i] ^= 1
        out[tuple(s)] += p
    return np.array([out[o] for o in sorted(out)]), sorted(out)


def toy():
    """-> parity features per outcome, pmfs of OFF and 3 classes, their means and covariances."""
    _, outs = pmf3()
    F = np.array([[(-1) ** sum(o[i] for i in f) for f in FEATS3] for o in outs], float)
    P = [pmf3()[0]] + [pmf3(BURST3[c])[0] for c in range(3)]
    mu = [p @ F for p in P]
    cov = [(F * p[:, None]).T @ F - np.outer(u, u) for p, u in zip(P, mu)]
    return F, P, mu, cov


def toy_rivals():
    F, P, mu, cov = toy()
    return F, P, mu, cov, X.Rivals(np.array(mu) - mu[0], lambda D: np.linalg.solve(cov[0], D), [-1, 0, 1, 2])


_V = {}


def vectors(n=20, k=8):
    if (n, k) not in _V:
        bars = np.array(list(itertools.combinations(range(n + k - 1), k - 1)), np.int16)
        e = np.hstack([np.full((len(bars), 1), -1, np.int16), bars, np.full((len(bars), 1), n + k - 1, np.int16)])
        _V[n, k] = np.diff(e, axis=1) - 1
    return _V[n, k]


def check_toy():
    """Union bound and each pair chance against exact enumeration of all 888,030 count vectors."""
    n = 20
    F, P, mu, cov, Rv = toy_rivals()
    V = vectors()
    assert len(V) == 888030
    lf = np.array([math.lgamma(i + 1) for i in range(n + 1)])
    z = V @ F / n - mu[0]
    score = np.array([((z - u) @ np.linalg.inv(cov[0]) * (z - u)).sum(axis=1) for u in Rv.mu]).T
    win = score.argmin(axis=1)
    used = 0
    for k in range(3):
        pr = np.exp(lf[n] - lf[V].sum(axis=1) + (V * np.log(P[k + 1])).sum(axis=1))
        assert abs(pr.sum() - 1) < 1e-9
        exact = pr[Rv.cls[win] != k].sum()
        o = k + 1
        SW = cov[k + 1] @ Rv.W
        m = X.margins(Rv, o, Rv.mu[o])
        v = X.variances(Rv, o, SW, np.einsum("ij,ij->j", Rv.W, SW))
        total = 0.0
        for r in range(4):
            if Rv.cls[r] == k:
                continue
            from scipy.stats import norm
            g = norm.cdf(-m[r] / np.sqrt(v[r] / n))
            e = pr[score[:, r] < score[:, o]].sum()
            total += g
            if e > 1e-3:
                used += 1
                assert 0.5 <= g / e <= 2, (k, r, g, e)
        assert abs(X.miss(Rv, k, Rv.mu[o], cov[k + 1], [n])[0] - min(total, 1)) < 1e-12
        assert exact <= 2 * total + 1e-3
    assert used >= 3, used                                            # the check has something to compare


def check_pair_score():
    rng = np.random.default_rng(3)
    for _ in range(20):
        k, nc = 12, 7
        H = rng.normal(size=(k, k))
        S0, St = H @ H.T + np.eye(k), np.diag(rng.uniform(0.5, 2, k))
        mu = np.vstack([np.zeros(k), rng.normal(size=(nc - 1, k))])
        Rv = X.Rivals(mu, lambda D: np.linalg.solve(S0, D), [-1] + [i // 3 for i in range(nc - 1)])
        t = rng.normal(size=k)
        A.check_pairs(Rv, [(0, 1, 4), (0, 2, 6), (0, 3, 0)], lambda key: (t, St), S0)


def check_rivals():
    F, P, mu, cov, Rv = toy_rivals()
    assert X.rivals_of(Rv, 1).tolist() == [True, True, False, True]
    got = X.miss(Rv, 1, Rv.mu[2], cov[2], [20])[0]
    o, SW = 2, cov[2] @ Rv.W
    from scipy.stats import norm
    want = 0.0
    for r in (0, 1, 3):
        w = np.linalg.solve(cov[0], Rv.mu[r] - Rv.mu[o])
        want += norm.cdf(-float(w @ ((Rv.mu[r] + Rv.mu[o]) / 2 - Rv.mu[o])) / math.sqrt(float(w @ cov[2] @ w) / 20))
    assert abs(got - want) < 1e-12


class Checks(unittest.TestCase):
    def test_no_sampling_and_held(self):
        c = R.exact_circuit(M.circuit((1, 12, 38)))
        for f in (c.compile_detector_sampler, c.compile_sampler):
            with self.assertRaises(AssertionError):
                f()
        xs, sp = A.classes_in(), S.split()
        self.assertFalse(any(sp[x[3]] == "HELD" for x in xs))

    def test_x09(self):
        xs = A.classes_in()
        tr = A.truths(xs)
        s = A.x09_signature()
        self.assertEqual(sum(x[3] == s for x in xs), 1)
        self.assertFalse(any(xs[i][3] == s for i in tr))
        self.assertFalse(any(v == A.X09 for v in A.NAMED.values()))

    def test_toy(self):
        check_toy()

    def test_pair_score(self):
        check_pair_score()

    def test_rivals(self):
        check_rivals()

    def test_limit_on_bank_states(self):
        feats = R.features("F0")
        signs = [Q.burst_signs(v, feats) for v in R.bank_signatures().values()]
        base = A.base_at(feats, 1.0)
        Rv, off = A.rivals(base, signs)
        for k, B in enumerate(signs):
            mu, St = Q.model_mean(base, B, 0.01) - off, Q.model_cov(base, B, 0.01)
            big, small = X.miss(Rv, k, mu, St, [10 ** 6, 2])
            self.assertLess(big, 1e-6)
            self.assertGreater(small, 0.05)

    def test_bank_pairs_by_brute_force(self):
        feats = R.features("F1")
        signs = [Q.burst_signs(v, feats) for v in R.bank_signatures().values()]
        bases = {f: A.base_at(feats, f) for f in (0.95, 1.0)}
        Rv, off = A.rivals(bases[1.0], signs)
        of = lambda key: (Q.model_mean(bases[key[2]], signs[key[0]], key[1]) - off, Q.model_cov(bases[key[2]], signs[key[0]], key[1]))  # noqa: E731
        A.check_pairs(Rv, [((0, 0.01, 1.0), 2, 5), ((1, 0.02, 0.95), 4, 0), ((3, 0.005, 0.95), 11, 7)], of, Q.model_cov(bases[1.0]))

    def test_equal_candidates(self):
        """A rival with the own class's mean always has chance one half."""
        mu = np.array([[0.0, 0], [1, 0], [1, 0], [0, 1]])
        Rv = X.Rivals(mu, lambda D: D, [-1, 0, 1, 2])
        self.assertGreaterEqual(X.miss(Rv, 0, mu[1], np.eye(2) * 1e-12, [1])[0], 0.5)

    def test_broken_versions_fail(self):
        real_m, real_r, real_i = X.margins, X.rivals_of, X.Rivals.__init__

        def wrong_cov(self, mu, solve, cls):                          # stands for S_true in place of S0
            real_i(self, mu, lambda D: solve(D) * np.linspace(0.5, 1.5, len(D))[:, None], cls)
        for nm, target, attr, fn, chk in (
                ("sign of m", X, "margins", lambda Rv, o, t: -real_m(Rv, o, t), check_pair_score),
                ("sign of m, toy", X, "margins", lambda Rv, o, t: -real_m(Rv, o, t), check_toy),
                ("dropped rivals", X, "rivals_of", lambda Rv, k: real_r(Rv, k) & (np.arange(len(Rv.cls)) != 0), check_rivals),
                ("another covariance in w", X.Rivals, "__init__", wrong_cov, check_pair_score)):
            chk()
            with self.subTest(nm), mock.patch.object(target, attr, fn), self.assertRaises((AssertionError, RuntimeError)):
                chk()

    def test_reading(self):
        self.assertEqual([A.label(c) for c in (418, 377, 376, 209, 208)], ["GO", "GO", "PARTIAL", "PARTIAL", "NO-GO"])
        self.assertEqual([A.verdict(*c) for c in ((400, 400), (300, 400), (100, 400), (300, 300), (100, 300), (100, 100))],
                         ["GO_L1", "GO_L2", "GO_L2", "PARTIAL", "PARTIAL", "NO-GO"])
        e = {"group": "DESIGN_1_3", "weight": 3, "support": [], "miss": {f"{q}|{f}": [0.05, 0.0, 0.0] for q in A.QS for f in A.FS}}
        self.assertEqual(len(A.passing([e], "DESIGN_1_3", 0.01, A.CORE_F, 0)), 1)
        e["miss"]["0.01|1.1"][0] = 1.0                                # outside the core: must not matter
        self.assertEqual(len(A.passing([e], "DESIGN_1_3", 0.01, A.CORE_F, 0)), 1)
        e["miss"]["0.01|1.05"][0] = 0.0501
        self.assertEqual(len(A.passing([e], "DESIGN_1_3", 0.01, A.CORE_F, 0)), 0)
        self.assertEqual(A.summarise([e])["DESIGN_1_3/L1/q0.01"]["pass_core"], 0)

    def test_pipeline_end_to_end(self):
        """family() with the bank states posing as classes (known models), so that a run cannot fail late."""
        sig = R.bank_signatures()
        xs = [("SEEN", 3, tuple(C.support(s)), v) for s, v in sig.items()]
        with mock.patch.object(A, "truths", lambda x: list(range(4))), mock.patch.object(A, "weight4", lambda *a: None):
            out, sanity, _ = A.family("F0", xs, lambda t: None)
        self.assertEqual((len(out), len(out[0]["miss"])), (4, len(A.QS) * len(A.FS)))
        self.assertIn("all_ok", sanity)
        A.summarise(out)

    def test_memory_limit(self):
        code = (f"import sys; sys.path.insert(0,{str(PKG)!r}); import limits, numpy as np\n"
                "limits.enforce(1<<30, 60)\n"
                "a=limits.peak_bytes(); b=np.ones(300<<20,np.uint8); assert 300<<20 < limits.peak_bytes()-a+(50<<20) < 400<<20\n"
                "try: np.ones(900<<20,np.uint8)\nexcept MemoryError: assert limits.peak_bytes() <= 1<<30; print('REFUSED')")
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "REFUSED"), p.stderr)

    def test_time_limit(self):
        code = f"import sys; sys.path.insert(0,{str(PKG)!r}); import limits, time; limits.enforce(1<<30, 1); time.sleep(30)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], timeout=25).returncode, 8)

    def test_source(self):
        for p in PKG.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                b = p.read_bytes()
                self.assertNotIn(b"\r\n", b, p.name)
                for bad in (b"C:" + b"\\Users", b"LEN" + b"OVO"):
                    self.assertNotIn(bad, b)


if __name__ == "__main__":
    unittest.main()
