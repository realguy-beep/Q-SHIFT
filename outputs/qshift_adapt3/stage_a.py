"""ADAPT3 stage A (PROTOCOL_ADAPT3.md section 4). Analytic; no sampling.

  python stage_a.py time               # TIMING.json: random matrices only; fixes the candidate restriction (section 9)
  python stage_a.py freeze             # ADAPT3A_FREEZE.json; computes no distance
  python stage_a.py run <new folder>
"""
from __future__ import annotations

import hashlib
import itertools
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import scipy.linalg as sl
from scipy.stats import chi2, ncx2

ROOT = Path(__file__).resolve().parent
A2DIR = ROOT.parent / "qshift_adapt2"
for _p in (A2DIR, ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import adapt2 as A2  # noqa: E402,I001  (blocks every sampler in this process)
import limits  # noqa: E402
import model as R  # noqa: E402
from adapt2 import A1, I  # noqa: E402
from model import C, M, Q, S  # noqa: E402

REPO = I.REPO
FREEZE = ROOT / "ADAPT3A_FREEZE.json"
OWN = ("PROTOCOL_ADAPT3.md", "stage_a.py", "TIMING.json", "tests/test_stage_a.py")
QC = tuple(round(0.005 + 0.00125 * i, 5) for i in range(13))
QX = (0.008, 0.010, 0.013)
ROWS, LEVEL, ACCEPT = 2_000, 0.99, 0.05
N5, N5_ALL, NEAREST = 400, 1196, 10
MEMORY, SECONDS = 8 << 30, 3600


# ------------------------------------------------------------------ truths
def weight5():
    """All classes of weight 5 that share no class of weight 1-4: {signature: sorted weight-5 supports}."""
    one = S.single_signatures()
    low = set(S.classes(4)[0])
    out = {}
    for sup in itertools.combinations(sorted(one), 5):
        s, _ = S.signature(sup, one)
        if s and s not in low:
            out.setdefault(s, []).append(sup)
    if len(out) != N5_ALL:
        raise AssertionError(f"weight-5 classes: {len(out)}")
    return out


def outside():
    """[(group, support, signature)]: OUT5, then the 764 DESIGN weight-4 classes. HELD never appears."""
    key = lambda kv: hashlib.sha256(("qshift-adapt3:" + json.dumps(sorted(kv[1]))).encode()).hexdigest()  # noqa: E731
    five = sorted(weight5().items(), key=key)[:N5]
    xs = [("OUT5", sorted(v)[0], s) for s, v in five]
    xs += [("OUT4", x[2], x[3]) for x in I.targets("F1") if x[0] == "DESIGN" and x[1] == 4]
    cat = {x[3] for x in A1.classes_in()}
    sp = S.split()
    if Counter(x[0] for x in xs) != {"OUT5": N5, "OUT4": 764} or any(s in cat or sp.get(s) == "HELD" for _, _, s in xs) \
            or any(s in sp for g, _, s in xs if g == "OUT5"):
        raise AssertionError("outside list")
    return xs


def list_hash():
    doc = [[g, list(v)] for g, v, _ in outside()] + [[g, list(v)] for g, _, v, _ in A1.classes_in()]
    return hashlib.sha256(json.dumps(doc).encode()).hexdigest()


# ------------------------------------------------------------------ distances
def own_cov(base, G, B, q):
    """Covariance of a class at strength q; G = 5 - B B' (None: OFF)."""
    if B is None:
        return Q.model_cov(base)
    K = base.L + 0.5 * np.log1p(-2 * q) * G
    np.exp(K, out=K)
    mu = Q.model_mean(base, B, q)
    K -= np.outer(mu, mu)
    return K


def dist(K, D):
    """Column-wise d' K^-1 d. -> (distances, dropped directions)."""
    s = Q.Solver(K)
    if s.V is None:
        Y = sl.solve_triangular(s.c[0], D, lower=True, check_finite=False)
    else:
        Y = s.V.T @ D
    return np.einsum("ij,ij->j", Y, Y), s.dropped


def table(base, signs, mux, pick, log=lambda x: None):
    """Distances [candidate, q, truth]; candidate 0 is OFF (its q columns are one model). pick: bool [candidate, truth]."""
    out = np.full((len(signs) + 1, len(QC), mux.shape[1]), np.inf)
    dropped = 0
    for c in range(len(signs) + 1):
        ix = np.flatnonzero(pick[c])
        if not len(ix):
            continue
        B = signs[c - 1] if c else None
        G = 5 - B @ B.T if c else None
        for j, q in enumerate(QC if c else QC[:1]):
            mu = Q.model_mean(base, B, q) if c else Q.model_mean(base)
            v, d = dist(own_cov(base, G, B, q), mux[:, ix] - mu[:, None])
            out[c, j, ix] = v
            dropped += d
        if c % 25 == 0:
            log(f"candidate {c}/{len(signs)}")
    return out, dropped


def nearest(base, signs, mux, k=NEAREST):
    """The k candidates (over OFF and classes) nearest to each truth by the fixed OFF-covariance score, min over the q grid."""
    s0 = Q.Solver(Q.model_cov(base))
    off = Q.model_mean(base)
    cls = [0] + [c + 1 for c in range(len(signs)) for _ in QC]
    mu = np.array([off] + [Q.model_mean(base, B, q) for B in signs for q in QC]) - off
    W = s0.solve(mu.T)
    a = np.einsum("ij,ji->i", mu, W)
    sc = a[:, None] - 2 * (W.T @ (mux - off[:, None]))
    best = np.full((len(signs) + 1, mux.shape[1]), np.inf)
    np.minimum.at(best, np.array(cls), sc)
    pick = np.zeros(best.shape, bool)
    np.put_along_axis(pick, np.argsort(best, axis=0, kind="stable")[:k], True, axis=0)
    return pick


def smallest(t):
    """Min over candidates and q. -> (value, flat position)."""
    f = t.reshape(-1, t.shape[2])
    i = f.argmin(axis=0)
    return f[i, np.arange(f.shape[1])], i


def brute_smallest(t, x):
    v = float("inf")
    for c in range(t.shape[0]):
        for j in range(t.shape[1]):
            if t[c, j, x] < v:
                v = float(t[c, j, x])
    return v


def accept(lam, dim):
    return ncx2.cdf(chi2.ppf(LEVEL, dim), dim, np.maximum(lam, 1e-300))


def label(k, n):
    return "GO" if k >= 0.9 * n else "PARTIAL" if k >= 0.5 * n else "NO-GO"


# ------------------------------------------------------------------ checks (section 7, those that need no samples)
def check_cov(feats):
    for nm, sig in R.bank_signatures().items():
        B = Q.burst_signs(sig, feats)
        base = A1.base_at(feats, 1.0)
        for q in (QC[0], 0.01, QC[-1]):
            E, w = R.exact_errors(C.support(nm), C.P0, C.P0, q)
            full = M.covariance(M.signs(E, feats), w)
            if np.abs(full - own_cov(base, 5 - B @ B.T, B, q)).max() > 1e-10:
                raise RuntimeError(f"check failed: covariance {nm} {q}")


def check_pairs(base, signs, mux, t, pick, rng, count=20):
    """Random finished pairs against a fresh general solve; the covariance is Q.model_cov's own."""
    for _ in range(count):
        x = int(rng.integers(mux.shape[1]))
        c = int(rng.choice(np.flatnonzero(pick[:, x])))
        j = int(rng.integers(len(QC))) if c else 0
        B, q = (signs[c - 1], QC[j]) if c else (None, None)
        d = mux[:, x] - Q.model_mean(base, B, q)
        v = float(d @ np.linalg.solve(Q.model_cov(base, B, q), d))
        if abs(v - t[c, j, x]) > 1e-9 * v:
            raise RuntimeError(f"check failed: pair {c} {j} {x}: {v} {t[c, j, x]}")


def check_zero(base, signs, rng):
    """A class's exact mean on its own q grid has distance 0 to itself."""
    for i in rng.choice(len(signs), 3, replace=False):
        B, q = signs[i], QC[4]
        D = Q.model_mean(base, B, q)[:, None] - np.array([Q.model_mean(base, B, QC[4]), Q.model_mean(base, B, QC[5])]).T
        v, _ = dist(own_cov(base, 5 - B @ B.T, B, q), D)
        if v[0] != 0 or not v[1] > 0:
            raise RuntimeError("check failed: zero at exact means")


# ------------------------------------------------------------------ timing, freeze
def timing():
    limits.enforce(MEMORY, SECONDS)
    rng = np.random.default_rng(0)
    k, nx, ncand = 2138, len(QX) * (N5 + 764), len(A1.classes_in()) * len(QC) + 1
    X = rng.normal(size=(k, k))
    K = X @ X.T + k * np.eye(k)

    class Fake:
        lm, L = np.zeros(k), K / K.max()
    B = rng.choice([-1.0, 1.0], (k, 5))
    G = 5 - B @ B.T
    D = rng.normal(size=(k, nx))
    sec = {}
    for name, n in (("all", nx), ("nearest", nx * NEAREST // 503 + 1)):
        t = time.time()
        for _ in range(5):
            dist(own_cov(Fake, G, B, 0.01), D[:, :n])
        sec[name] = (time.time() - t) / 5
    mins = {a: round(b * ncand / 60, 1) for a, b in sec.items()}
    doc = {"note": "random matrices only", "truth_columns": nx, "models": ncand, "seconds_per_model": sec, "minutes": mins,
           "restrict_to_nearest": mins["all"] > 45, "peak_gb": round(limits.peak_bytes() / 2 ** 30, 2)}
    (ROOT / "TIMING.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(doc)


def restrict():
    return json.loads((ROOT / "TIMING.json").read_text(encoding="utf-8"))["restrict_to_nearest"]


def files():
    return sorted(set(A2.files()) | {(ROOT / f).relative_to(REPO).as_posix() for f in OWN} |
                  {A2.FREEZE.relative_to(REPO).as_posix()})


def deps_ok():
    fz = json.loads(A2.FREEZE.read_text(encoding="utf-8"))["files"]
    return A2.deps_ok() and all(I.sha(REPO / f) == v for f, v in fz.items())


def freeze():
    if not deps_ok():
        raise SystemExit("an earlier study differs from its freeze")
    doc = {"schema": "qshift-adapt3a-freeze-1", "files": {f: I.sha(REPO / f) for f in files()}, "runtime": I.runtime(),
           "lists_sha256": list_hash(), "q_candidates": QC, "q_truth": QX, "rows": ROWS, "level": LEVEL, "accept": ACCEPT,
           "restrict_to_nearest": restrict()}
    with open(FREEZE, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(doc, indent=1, sort_keys=True) + "\n")


def verify():
    fz = json.loads(FREEZE.read_text(encoding="utf-8"))
    bad = [f for f in sorted(set(fz["files"]) | set(files())) if fz["files"].get(f) != I.sha(REPO / f)]
    if bad or fz["runtime"] != I.runtime() or fz["lists_sha256"] != list_hash() or not deps_ok():
        raise SystemExit(f"differs from the freeze: {bad}")
    git = lambda *a: subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
    if git("status", "--porcelain", "--untracked-files=no") or not git("ls-files", FREEZE.relative_to(REPO).as_posix()):
        raise SystemExit("the freeze is not committed, or tracked files are modified")
    return {"head": git("rev-parse", "HEAD"), "freeze_sha256": I.sha(FREEZE), "runtime": I.runtime()}


# ------------------------------------------------------------------ run
def summarise(rows):
    out = {}
    for g in ("OUT5", "OUT4"):
        for q in QX:
            for L in (1, 2):
                a = np.array([e["accept"][f"{q}/L{L}"] for e in rows if e["group"] == g])
                lam = np.array([e["lam"][str(q)] for e in rows if e["group"] == g]) * L
                out[f"{g}/L{L}/q{q}"] = {"classes": len(a), "rejectable": int((a <= ACCEPT).sum()), "mean_accept": float(a.mean()),
                                         "lambda_min_median_max": [float(v) for v in np.quantile(lam, (0, .5, 1))]}
    return out


def reading(summary):
    s = summary["OUT5/L1/q0.01"]
    return {"family": "F1", "L": 1, "q_x": 0.01, "of": s["classes"], "rejectable": s["rejectable"],
            "reading": label(s["rejectable"], s["classes"])}


def run(folder):
    limits.enforce(MEMORY, SECONDS)
    prov = verify()
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.time()

    def log(x):
        with open(out / "progress.txt", "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{time.time() - t0:8.0f} {x}\n")

    def write(name, obj):
        with open(out / name, "x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(obj, sort_keys=True, default=float) + "\n")
    try:
        feats = R.features("F1")
        check_cov(feats)
        base, classes, xs = A1.base_at(feats, 1.0), A1.classes_in(), outside()
        signs = [Q.burst_signs(c[3], feats) for c in classes]
        rng = np.random.default_rng(20261125)
        check_zero(base, signs, rng)
        log("covariance and zero checks passed")
        mux = np.array([Q.model_mean(base, Q.burst_signs(x[2], feats), q) for x in xs for q in QX]).T
        pick = nearest(base, signs, mux) if restrict() else np.ones((len(signs) + 1, mux.shape[1]), bool)
        t, dropped = table(base, signs, mux, pick, log)
        check_pairs(base, signs, mux, t, pick, rng)
        lam, pos = smallest(t)
        for x in rng.choice(mux.shape[1], 20, replace=False):
            if brute_smallest(t, x) != lam[x]:
                raise RuntimeError("check failed: minimum")
    except RuntimeError as err:
        write("CHECK_FAILED.json", {"error": str(err), **prov})
        raise
    k = len(feats)
    rows = []
    for i, (g, sup, _) in enumerate(xs):
        e = {"group": g, "support": list(sup), "lam": {}, "at": {}, "accept": {}}
        for b, q in enumerate(QX):
            x = i * len(QX) + b
            c, j = divmod(int(pos[x]), len(QC))
            e["lam"][str(q)] = ROWS * lam[x]
            e["at"][str(q)] = ["OFF"] if c == 0 else [list(classes[c - 1][2]), QC[j]]
            for L in (1, 2):
                e["accept"][f"{q}/L{L}"] = float(accept(ROWS * L * lam[x], k))
        rows.append(e)
    s = summarise(rows)
    write("PROVENANCE.json", prov)
    write("CLASSES.json", rows)
    write("SUMMARY.json", {"dropped_directions": dropped, "restricted": restrict(), "dim": k, "table": s})
    write("READING.json", reading(s))
    log(f"done peak_gb {limits.peak_bytes() / 2 ** 30:.2f}")


if __name__ == "__main__":
    {"freeze": lambda: freeze(), "time": lambda: timing(), "run": lambda: run(sys.argv[2])}[sys.argv[1]]()
