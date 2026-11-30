"""Detector rows -> sufficient statistics. No Stim, no project imports (shared by the sampler child and the parent)."""
from __future__ import annotations

import numpy as np


def sums(rows, pairs):
    """-> [firings of each detector] + [odd-parity count of each pair]."""
    x = np.asarray(rows, np.int64)
    k = x.sum(axis=0)
    both = (x.astype(np.float64).T @ x).round().astype(np.int64)           # co-firings; exact below 2^53
    a, b = np.asarray(pairs, int).T
    return np.concatenate([k, k[a] + k[b] - 2 * both[a, b]])


def means(s, n):
    """+-1 parity means of every feature, from sums."""
    return 1 - 2 * np.asarray(s, float) / n
