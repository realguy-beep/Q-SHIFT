"""ADAPT1 section 4: the MISS index. Pure functions; the tests break them on purpose.

Score of candidate c on feature means z: (z - mu_c)' S0^-1 (z - mu_c). Candidate r beats o when w.z > (a_r - a_o) / 2 with
w = S0^-1 (mu_r - mu_o) and a_c = mu_c' S0^-1 mu_c. Means are centred on OFF, which changes nothing but the rounding."""
from __future__ import annotations

import numpy as np
from scipy.stats import norm


class Rivals:
    """mu: candidates x features, centred. S0: the fixed covariance. cls: class number of each candidate (OFF: -1)."""

    def __init__(self, mu, solve, cls):
        self.mu, self.cls = np.asarray(mu, float), np.asarray(cls)
        self.W = solve(self.mu.T)                                         # features x candidates
        self.a = np.einsum("ij,ji->i", self.mu, self.W)


def margins(R, o, mu_true):
    """m for every candidate r against o (positive: o wins on average)."""
    d = R.W.T @ mu_true
    return (R.a - R.a[o]) / 2 - (d - d[o])


def variances(R, o, SW, diag):
    """w' S_true w for every r, per row. SW = S_true W; diag = diagonal of W' S_true W."""
    return np.maximum(diag + diag[o] - 2 * (R.W.T @ SW[:, o]), 0)


def rivals_of(R, k):
    return R.cls != k


def miss(R, k, mu_true, S_true, ns):
    """Upper bound (Gaussian approximation) on the chance that the winner is not class k, for each n."""
    SW = S_true @ R.W
    diag = np.einsum("ij,ij->j", R.W, SW)
    others = rivals_of(R, k)
    best = np.full(len(ns), np.inf)
    for o in np.flatnonzero(R.cls == k):
        m, v = margins(R, o, mu_true)[others], variances(R, o, SW, diag)[others]
        for i, n in enumerate(ns):
            sd = np.sqrt(v / n)
            z = np.divide(-m, sd, out=np.where(m > 0, -np.inf, np.inf), where=sd > 0)
            best[i] = min(best[i], norm.cdf(z).sum())
    return np.minimum(best, 1.0)
