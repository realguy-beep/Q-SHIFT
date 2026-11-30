"""FB1's identification process: ADAPT2's carry and naming, ADAPT3's R1 acceptance, frozen code imported unchanged.

A separate process because ADAPT/IDENT1 block every Stim sampler at import; the episode process must sample.
No sampling and no decoding here.

stdin:  one JSON line per request {"state": bank state for the carry, "pre_k": [120], "pre_n": int, "sums": [2138], "n": int}
stdout: one header line {"pairs": [...], "tau": {"1": .., "2": ..}}, then one line per request
        {"carry": g, "class": index or -1 (OFF), "T": n-scaled R1 statistic, "accept": bool}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
A3 = ROOT.parent / "qshift_adapt3"
if str(A3) not in sys.path:
    sys.path.insert(0, str(A3))
import stage_b as SB  # noqa: E402,I001  (blocks every sampler in this process)
from stage_b import A1, A2, FT, Q, R  # noqa: E402

TABLE = A3 / "results" / "analysisB1" / "TABLE.json"


def taus():
    t = json.loads(TABLE.read_text(encoding="utf-8"))
    return {str(L): t[f"F1/L{L}"]["tau"]["R1"] for L in (1, 2)}


class Carry:
    """ADAPT2's carry with the pre-change state as a parameter (ADAPT2 fixed it to A; equal for A, tested)."""

    def __init__(self, state):
        feats = R.features("F0")
        sig = None if state == "OFF" else R.bank_signatures()[state]
        B = None if sig is None else Q.burst_signs(sig, feats)
        self.rate = {g: (1 - Q.model_mean(A1.base_at(feats, g), B, None if B is None else 0.01)) / 2 for g in A2.CARRY}

    pick = A2.Carry.pick


def rule_at(g, classes):
    """ADAPT2's Rule for F1, computed at one carried background only (its loop reads A2.CARRY at call time)."""
    keep = A2.CARRY
    A2.CARRY = (g,)
    try:
        return A2.Rule("F1", classes)
    finally:
        A2.CARRY = keep


class Identifier:
    def __init__(self):
        self.classes = A1.classes_in()
        self.feats = R.features("F1")
        self.tau = taus()
        self.carries, self.rules, self.fits = {}, {}, {}

    def __call__(self, state, pre_k, pre_n, sums, n):
        if state not in self.carries:
            self.carries[state] = Carry(state)
        g = self.carries[state].pick(np.asarray(pre_k, float), pre_n)
        if g not in self.rules:
            self.rules[g], self.fits[g] = rule_at(g, self.classes), SB.Fit("F1", g)
        z = FT.means(np.asarray(sums, float), n)
        c, _ = self.rules[g].classify(z, g, n)
        B = Q.burst_signs(self.classes[c][3], self.feats) if c >= 0 else None
        T = float(n * SB.smallest(self.fits[g].values(B, z[:, None]))[0][0])
        return {"carry": g, "class": c, "T": T, "accept": bool(T <= self.tau[str(n // A2.ROWS)])}


def main():
    ident = Identifier()
    print(json.dumps({"pairs": A2.pairs(), "tau": ident.tau}), flush=True)
    for line in sys.stdin:
        r = json.loads(line)
        print(json.dumps(ident(r["state"], r["pre_k"], r["pre_n"], r["sums"], r["n"])), flush=True)


if __name__ == "__main__":
    main()
