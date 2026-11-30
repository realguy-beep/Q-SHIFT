"""ADAPT1 stage 1 (PROTOCOL_ADAPT1.md).

  python adapt1.py time               # TIMING.json: random matrices only
  python adapt1.py freeze             # ADAPT1_FREEZE.json; computes no index
  python adapt1.py run <new folder>   # separate approval
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.stats import binom, norm

ROOT = Path(__file__).resolve().parent
ROB = ROOT.parent / "qshift_identifiability_rob1"
for _p in (ROB, ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import model as R  # noqa: E402,I001  (blocks every sampler)
import rob1 as RB  # noqa: E402
import index1 as X  # noqa: E402
import limits  # noqa: E402
from model import C, M, Q, S  # noqa: E402
import ident1 as I  # noqa: E402

REPO = I.REPO
FREEZE = ROOT / "ADAPT1_FREEZE.json"
OWN = ("PROTOCOL_ADAPT1.md", "AMENDMENT_A1_PROPOSED.md", "index1.py", "limits.py", "adapt1.py", "TIMING.json", "tests/test_adapt1.py")
QS = (0.005, 0.01, 0.02)
FS = (0.90, 0.95, 1.00, 1.05, 1.10)
CORE_F = (0.95, 1.00, 1.05)
LS = (1, 2, 3)
ROWS = 2_000
X09 = (7, 14, 42)
CUT = (377, 209)
LIMIT = 0.05
MEMORY, SECONDS = 8 << 30, 3600
NAMED = {"E": (9, 25, 53), "V06": (1, 42, 47)}


# ------------------------------------------------------------------ freeze
def files():
    return sorted(set(I.files()) | {(ROOT / f).relative_to(REPO).as_posix() for f in OWN} |
                  {(ROB / f).relative_to(REPO).as_posix() for f in ("ROB1_FREEZE.json",)})


def rob_ok():
    """Source and data of ROB1 and IDENT1 are the frozen ones (runtime included)."""
    fz = json.loads(RB.FREEZE.read_text(encoding="utf-8"))
    return all(I.sha(REPO / f) == h for f, h in fz["files"].items()) and fz["runtime"] == I.runtime()


def classes_in():
    """Weight 1-3 DESIGN and SEEN classes: [(group, weight, support, signature)]. HELD never appears."""
    xs = [x for x in RB.target_list() if x[1] <= 3 and x[0] in ("DESIGN_1_3", "SEEN")]
    sp = S.split()
    if any(sp[x[3]] == "HELD" for x in xs) or Counter(x[0] for x in xs)["DESIGN_1_3"] != 418:
        raise AssertionError("class list")
    return xs


def x09_signature():
    return S.signature(X09, S.single_signatures())[0]


def truths(xs):
    """Indices into xs of the true classes: every class except X09's."""
    s = x09_signature()
    out = [i for i, x in enumerate(xs) if x[3] != s]
    if len(out) != len(xs) - 1:
        raise AssertionError("X09's class must be present once as a rival and never as a truth")
    return out


def list_hash():
    return hashlib.sha256(json.dumps([[a, b, list(c)] for a, b, c, _ in classes_in()]).encode()).hexdigest()


def freeze():
    if not rob_ok():
        raise SystemExit("ROB1 or IDENT1 differs from its freeze")
    doc = {"schema": "qshift-adapt1-freeze-1", "files": {f: I.sha(REPO / f) for f in files()}, "runtime": I.runtime(),
           "classes_sha256": list_hash(), "classes": dict(Counter(x[0] for x in classes_in())), "q": QS, "f": FS, "L": LS,
           "rows": ROWS, "cut_offs": CUT, "limit": LIMIT, "timing": json.loads((ROOT / "TIMING.json").read_text(encoding="utf-8"))}
    with open(FREEZE, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(doc, indent=1, sort_keys=True) + "\n")


def verify():
    fz = json.loads(FREEZE.read_text(encoding="utf-8"))
    bad = [f for f in sorted(set(fz["files"]) | set(files())) if fz["files"].get(f) != I.sha(REPO / f)]
    if bad or fz["runtime"] != I.runtime() or fz["classes_sha256"] != list_hash() or not rob_ok():
        raise SystemExit(f"differs from the freeze: {bad}")
    git = lambda *a: subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
    if git("status", "--porcelain", "--untracked-files=no") or not git("ls-files", FREEZE.relative_to(REPO).as_posix()):
        raise SystemExit("the freeze is not committed, or tracked files are modified")
    return {"head": git("rev-parse", "HEAD"), "freeze_sha256": I.sha(FREEZE), "runtime": I.runtime()}


# ------------------------------------------------------------------ model set-up
def base_at(feats, f):
    p = round(f * C.P0, 10)
    return R.ExactBase(feats, (p, p))


def rivals(base0, signs):
    """OFF and every class at every q; means centred on OFF."""
    off = Q.model_mean(base0)
    mu, cls = [np.zeros_like(off)], [-1]
    for i, B in enumerate(signs):
        for q in QS:
            mu.append(Q.model_mean(base0, B, q) - off)
            cls.append(i)
    return X.Rivals(np.array(mu), Q.Solver(Q.model_cov(base0)).solve, cls), off


def brute(R_, o, r, mu_true, S_true, S0):
    """m and variance for one pair, written out without the shared matrices."""
    w = np.linalg.solve(S0, R_.mu[r] - R_.mu[o])
    return float(w @ ((R_.mu[r] + R_.mu[o]) / 2 - mu_true)), float(w @ S_true @ w)


def check_pairs(Rv, pairs, truth_of, S0):
    """Section 6 'pair score': pairs = [(truth key, o, r)]; truth_of(key) -> (mu_true, S_true)."""
    for key, o, r in pairs:
        mu, St = truth_of(key)
        SW = St @ Rv.W
        m = X.margins(Rv, o, mu)[r]
        v = X.variances(Rv, o, SW, np.einsum("ij,ij->j", Rv.W, SW))[r]
        bm, bv = brute(Rv, o, r, mu, St, S0)
        if abs(m - bm) > 1e-10 * abs(bm) or abs(v - bv) > 1e-10 * abs(bv):
            raise RuntimeError(f"check failed: pair score {key} {o} {r}")


# ------------------------------------------------------------------ timing
def timing():
    limits.enforce(MEMORY, SECONDS)
    rng = np.random.default_rng(0)
    k, n_cls = 2138, len(classes_in())
    nc = n_cls * len(QS) + 1
    A = rng.normal(size=(k, k))
    K = A @ A.T + k * np.eye(k)

    class Fake:
        lm, L = np.zeros(k), K / K.max()
    B = rng.choice([-1.0, 1.0], (k, 5))
    Rv = X.Rivals(rng.normal(size=(nc, k)) * 1e-3, Q.Solver(K).solve, [-1] + [i for i in range(n_cls) for _ in QS])
    t = time.time()
    for j in range(3):
        X.miss(Rv, j, np.zeros(k), Q.model_cov(Fake, B, 0.01), [ROWS * x for x in LS])
    s = (time.time() - t) / 3
    n = (n_cls - 1) * len(QS) * len(FS)
    doc = {"note": "random matrices only", "features": k, "candidates": nc, "truth_models": n, "seconds_per_model": round(s, 3),
           "f1_minutes": round(n * s / 60, 1), "peak_gb": round(limits.peak_bytes() / 2 ** 30, 2)}
    (ROOT / "TIMING.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(doc)


# ------------------------------------------------------------------ run
def family(fam, xs, log):
    feats = R.features(fam)
    signs = [Q.burst_signs(x[3], feats) for x in xs]
    bases = {f: base_at(feats, f) for f in FS}
    Rv, off = rivals(bases[1.0], signs)
    S0 = Q.model_cov(bases[1.0])
    tr = truths(xs)
    of = lambda key: (Q.model_mean(bases[key[2]], signs[key[0]], key[1]) - off, Q.model_cov(bases[key[2]], signs[key[0]], key[1]))  # noqa: E731
    rng = np.random.default_rng(20261125)
    pairs = []
    for _ in range(20):
        i = int(rng.choice(tr))
        o = 1 + i * len(QS) + int(rng.integers(len(QS)))
        r = int(rng.choice(np.flatnonzero(Rv.cls != i)))
        pairs.append(((i, QS[int(rng.integers(3))], FS[int(rng.integers(5))]), o, r))
    check_pairs(Rv, pairs, of, S0)
    log(f"{fam} pair-score check passed")
    res = {i: {} for i in tr}
    ns = [ROWS * x for x in LS]
    for f in FS:
        for j, i in enumerate(tr):
            for q in QS:
                mu, St = of((i, q, f))
                res[i][f"{q}|{f}"] = [float(v) for v in X.miss(Rv, i, mu, St, ns)]
            if j % 50 == 0:
                log(f"{fam} f={f} truth {j}/{len(tr)}")
    out = [{"group": xs[i][0], "weight": xs[i][1], "support": list(xs[i][2]), "miss": res[i]} for i in tr]
    sanity = gaussian_sanity(xs, tr, signs, bases[1.0], feats) if fam == "F0" else None
    return out, sanity, weight4(feats, bases[1.0], Rv, off)


def gaussian_sanity(xs, tr, signs, base, feats):
    """20 (truth, rival) SEEN pairs, single best detector: exact binomial error against the Gaussian one (reported only)."""
    seen, rows, k = [i for i in tr if xs[i][0] == "SEEN"], [], np.arange(ROWS + 1)
    for u in range(20):
        a, b = (R.rates(Q.model_mean(base, signs[seen[(v * u + w) % len(seen)]], 0.01), feats) for v, w in ((1, 0), (3, 1)))
        sa, sb = np.sqrt(a * (1 - a)), np.sqrt(b * (1 - b))
        d = int(((a - b) ** 2 / (sa + sb) ** 2).argmax())
        if a[d] == b[d]:
            continue
        g = float(norm.cdf(-np.sqrt(ROWS) * abs(a[d] - b[d]) / (sa[d] + sb[d])))
        e = float(0.5 * np.minimum(binom.pmf(k, ROWS, a[d]), binom.pmf(k, ROWS, b[d])).sum())
        rows.append({"gauss": g, "exact": e, "ok": bool(e < 1e-6 or 0.5 <= g / e <= 2)})
    return {"rows": rows, "all_ok": all(r["ok"] for r in rows)}


def weight4(feats, base, Rv, off):
    """Descriptive: 200 weight-4 DESIGN classes at q = 0.01. Is some catalogue class nearer than OFF?"""
    xs = [x for x in RB.target_list() if x[0] == "DESIGN_4"]
    near, dist = 0, []
    for x in xs:
        mu = Q.model_mean(base, Q.burst_signs(x[3], feats), 0.01) - off
        # (mu - mu_c)' S0^-1 (mu - mu_c) up to a common constant
        s = Rv.a - 2 * (Rv.W.T @ mu)
        near += bool(s[1:].min() < s[0])
        dist.append(float(s[0] - s[1:].min()))
    return {"classes": len(xs), "nearer_to_a_catalogue_class_than_to_OFF": int(near), "smallest_gap_to_OFF": min(dist)}


def passing(out, group, q, fs, li, limit=LIMIT):
    return [e for e in out if e["group"] == group and all(e["miss"][f"{q}|{f}"][li] <= limit for f in fs)]


def label(c):
    return "GO" if c >= CUT[0] else "PARTIAL" if c >= CUT[1] else "NO-GO"


def verdict(c1, c2):
    """Section 5 as one reading."""
    a, b = label(c1), label(c2)
    return "GO_L1" if a == "GO" else "GO_L2" if b == "GO" else "NO-GO" if (a, b) == ("NO-GO", "NO-GO") else "PARTIAL"


def summarise(out):
    t = {}
    for g in ("DESIGN_1_3", "SEEN"):
        n = sum(e["group"] == g for e in out)
        for li, L in enumerate(LS):
            for q in QS:
                t[f"{g}/L{L}/q{q}"] = {"classes": n, "pass_core": len(passing(out, g, q, CORE_F, li)),
                                       "pass_all_f": len(passing(out, g, q, FS, li)),
                                       "pass_by_f": {str(f): len(passing(out, g, q, (f,), li)) for f in FS},
                                       "by_weight": {str(w): [len([e for e in passing(out, g, q, CORE_F, li) if e["weight"] == w]),
                                                              sum(e["group"] == g and e["weight"] == w for e in out)] for w in (1, 2, 3)}}
    return t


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
    xs = classes_in()
    got = {}
    try:
        for fam in ("F0", "F1"):
            got[fam] = family(fam, xs, log)
    except RuntimeError as err:
        write("CHECK_FAILED.json", {"error": str(err), **prov})
        raise
    write("PROVENANCE.json", prov)
    sm = {}
    for fam, (res, sanity, w4) in got.items():
        sm[fam] = summarise(res)
        write(f"{fam}.json", res)
        write(f"{fam}_SUMMARY.json", sm[fam])
        write(f"{fam}_OTHER.json", {"gaussian_sanity": sanity, "weight4": w4})
        one = S.single_signatures()
        sig = {nm: S.signature(v, one)[0] for nm, v in NAMED.items()}
        by = {S.signature(e["support"], one)[0]: e for e in res}
        write(f"{fam}_NAMED.json", {nm: by[s]["miss"] for nm, s in sig.items()})
    c = [sm["F1"][f"DESIGN_1_3/L{L}/q0.01"]["pass_core"] for L in (1, 2)]
    write("READING.json", {"family": "F1", "q_x": 0.01, "of": 418, "pass_L1": c[0], "pass_L2": c[1], "L1": label(c[0]), "L2": label(c[1]),
                           "reading": verdict(*c)})
    log(f"done peak_gb {limits.peak_bytes() / 2 ** 30:.2f}")


if __name__ == "__main__":
    {"freeze": lambda: freeze(), "time": lambda: timing(), "run": lambda: run(sys.argv[2])}[sys.argv[1]]()
