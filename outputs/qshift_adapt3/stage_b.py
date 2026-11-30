"""ADAPT3 stage B (PROTOCOL_ADAPT3.md sections 3, 5-7).

  python stage_b.py time
  python stage_b.py freeze
  python stage_b.py run <new folder> --approve <sha256 of ADAPT3B_FREEZE.json>    # SAMPLES; owner approval only
  python stage_b.py analyze <run folder> <new folder>
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import scipy.linalg as sl
from scipy.stats import chi2

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import stage_a as SA  # noqa: E402,I001  (blocks every sampler in this process)
import features as FT  # noqa: E402
import limits  # noqa: E402
import model as R  # noqa: E402
from stage_a import A1, A2, I, QC, S  # noqa: E402
from model import C, Q  # noqa: E402

REPO = I.REPO
FREEZE = ROOT / "ADAPT3B_FREEZE.json"
READA = ROOT / "results" / "run1" / "READING.json"
OWN = ("stage_b.py", "TIMING_B.json", "BUILD_NOTES_B.md", "tests/test_stage_b.py", "ADAPT3A_FREEZE.json", "STAGE_A_RESULTS.md",
       "results/run1/READING.json")
MEMORY, SECONDS = 8 << 30, 3600
PRE, ROWS, LS, FAMS = A2.PRE, A2.ROWS, A2.LS, A2.FAMS
GROUPS = {"CAL": 415, "IN": 418, "OUT5": 400, "OUT4": 764, "NULL": 200}
RULES = ("R0", "R1", "R2")


# ------------------------------------------------------------------ samples
def seed(name, part):
    v = A2.h("qshift-adapt3", name, part) >> 2
    if v < 2 ** 32:
        raise AssertionError("seed too small")
    return v


def samples():
    """[(name, group, support or None, class signature or None, f, q)]; HELD and X09 never appear."""
    cls, x09, rows = A1.classes_in(), A1.x09_signature(), []

    def add(name, group, sup, sig, q=None):
        pick = lambda v, k: v[A2.h("qshift-adapt3", name, k) % len(v)]  # noqa: E731
        rows.append((name, group, sup, sig, pick(A2.TRUE_F, "f"), q if q else pick(A2.TRUE_Q, "q")))
    tag = lambda sup: "_".join(map(str, sup))  # noqa: E731
    for x in cls:
        if x[0] == "SEEN" and x[3] != x09:
            for u in range(5):
                add(f"CAL-{tag(x[2])}-{u}", "CAL", x[2], x[3])
    for x in cls:
        if x[0] == "DESIGN_1_3":
            add(f"IN-{tag(x[2])}", "IN", x[2], x[3])
    for g, sup, sig in SA.outside():
        add(f"{g}-{tag(sup)}", g, sup, sig)
    sig_a = R.bank_signatures()["A"]
    for u in range(100):
        add(f"NULL-OFF-{u}", "NULL", None, None)
        add(f"NULL-A-{u}", "NULL", tuple(C.support("A")), sig_a, 0.01)
    sp = S.split()
    if Counter(r[1] for r in rows) != GROUPS or any(sp.get(r[3]) == "HELD" or r[3] == x09 for r in rows):
        raise AssertionError("sample list")
    sd = {seed(r[0], p) for r in rows for p in ("pre", "post")}
    old = {A2.seed(r[0], p) for r in A2.samples() for p in ("pre", "post")}
    if len(sd) != 2 * len(rows) or sd & old:
        raise AssertionError("seed collision")
    return rows


# ------------------------------------------------------------------ the reject statistic (R1)
class Fit:
    """n-free T(q) = (z - mu_c(q))' Sigma_c(q)^-1 (z - mu_c(q)) for every q of the grid, at one background.

    A feature no burst error flips has mean factor 1 and, after dividing every feature by its burst factor, a covariance row equal
    to the OFF one. Those rows are factored once; each q needs only the flipped block."""

    def __init__(self, fam, g):
        self.base = A1.base_at(R.features(fam), g)
        self.mu0 = Q.model_mean(self.base)
        self.K0 = Q.model_cov(self.base)

    def off(self, Z):
        return SA.dist(self.K0, Z - self.mu0[:, None])[0][None]

    def values(self, B, Z, qs=QC):
        """Z: [features, samples] -> [q, samples]."""
        if B is None:
            return self.off(Z)
        h = 5 - B.sum(axis=1)
        u, t = np.flatnonzero(h == 0), np.flatnonzero(h)
        Lu = sl.cholesky(self.K0[np.ix_(u, u)], lower=True, check_finite=False)
        X = sl.solve_triangular(Lu, self.K0[np.ix_(u, t)], lower=True, check_finite=False)
        y = sl.solve_triangular(Lu, Z[u] - self.mu0[u, None], lower=True, check_finite=False)
        S0, carry, fixed = X.T @ X, X.T @ y, np.einsum("ij,ij->j", y, y)
        W = 5 - B[t] @ B[t].T - h[t][:, None] - h[t][None, :]
        Ltt, m = self.base.L[np.ix_(t, t)], self.mu0[t]
        mm = np.outer(m, m)
        out = np.empty((len(qs), Z.shape[1]))
        for j, q in enumerate(qs):
            a = 0.5 * np.log1p(-2 * q)
            K = np.exp(Ltt + a * W) - mm - S0
            d = Z[t] * np.exp(-a * h[t])[:, None] - m[:, None] - carry
            v = sl.solve_triangular(sl.cholesky(K, lower=True, check_finite=False, overwrite_a=True), d, lower=True, check_finite=False)
            out[j] = fixed + np.einsum("ij,ij->j", v, v)
        return out


def slow_values(fit, B, z, qs=QC):
    """Second path: the full model at every q and a general solve."""
    if B is None:
        d = z - fit.mu0
        return np.array([d @ np.linalg.solve(fit.K0, d)])
    out = []
    for q in qs:
        d = z - Q.model_mean(fit.base, B, q)
        out.append(d @ np.linalg.solve(Q.model_cov(fit.base, B, q), d))
    return np.array(out)


def smallest(v):
    """Min over q (axis 0). -> (value, index)."""
    i = v.argmin(axis=0)
    return v[i, np.arange(v.shape[1])], i


# ------------------------------------------------------------------ R2's weight-4 templates
def design4_signs(feats):
    return [Q.burst_signs(x[2], feats) for x in SA.outside() if x[0] == "OUT4"]


def template_scores(rule, signs4, g, D):
    """Lowest identification score of any weight-4 DESIGN class, up to the same constant as rule.a - 2 W'd. D: [features, samples]."""
    base = A1.base_at(R.features("F1" if rule.k > 120 else "F0"), g)
    best = np.full(D.shape[1], np.inf)
    for i in range(0, len(signs4), 100):
        mu = np.array([Q.model_mean(base, B, q) for B in signs4[i:i + 100] for q in A2.CAND_Q]) - rule.off0
        W = rule.solve(mu.T)
        s = np.einsum("ij,ji->i", mu, W)[:, None] - 2 * (W.T @ D)
        best = np.minimum(best, s.min(axis=0))
    return best


def winner_scores(rule, g, D):
    return (rule.a[g][:, None] - 2 * (rule.W[g].T @ D)).min(axis=0)


# ------------------------------------------------------------------ freeze
def files():
    return sorted(set(SA.files()) | {(ROOT / f).relative_to(REPO).as_posix() for f in OWN})


def sample_hash():
    return hashlib.sha256(json.dumps([[a, b, c and list(c), f, q] for a, b, c, _, f, q in samples()]).encode()).hexdigest()


def deps_ok():
    fz = json.loads(SA.FREEZE.read_text(encoding="utf-8"))["files"]
    return SA.deps_ok() and all(I.sha(REPO / f) == v for f, v in fz.items()) and \
        json.loads(READA.read_text(encoding="utf-8"))["reading"] == "GO"


def freeze():
    if not deps_ok():
        raise SystemExit("an earlier study differs from its freeze, or stage A is not GO")
    doc = {"schema": "qshift-adapt3b-freeze-1", "files": {f: I.sha(REPO / f) for f in files()}, "runtime": I.runtime(),
           "samples_sha256": sample_hash(), "groups": GROUPS, "q_candidates": QC, "true_f": A2.TRUE_F, "true_q": A2.TRUE_Q}
    with open(FREEZE, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(doc, indent=1, sort_keys=True) + "\n")


def verify():
    fz = json.loads(FREEZE.read_text(encoding="utf-8"))
    bad = [f for f in sorted(set(fz["files"]) | set(files())) if fz["files"].get(f) != I.sha(REPO / f)]
    if bad or fz["runtime"] != I.runtime() or fz["samples_sha256"] != sample_hash() or not deps_ok():
        raise SystemExit(f"differs from the freeze: {bad}")
    git = lambda *a: subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
    if git("status", "--porcelain", "--untracked-files=no") or not git("ls-files", FREEZE.relative_to(REPO).as_posix()):
        raise SystemExit("the freeze is not committed, or tracked files are modified")
    return {"head": git("rev-parse", "HEAD"), "freeze_sha256": I.sha(FREEZE), "runtime": I.runtime()}


# ------------------------------------------------------------------ run (samples)
def draw(out, rows, freeze_sha, env, fake=False):
    """As ADAPT2's: one child, one job at a time, durable intent before and confirmation after each job, no retries."""
    with open(out / "journal.jsonl", "x", encoding="utf-8", newline="\n") as jn, \
            open(out / "stats.jsonl", "x", encoding="utf-8", newline="\n") as st, open(out / "child.log", "xb") as log:
        p = subprocess.Popen([sys.executable, "-B", str(A2.ROOT / "sampler_child.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=log, env=env, text=True, cwd=A2.ROOT)
        try:
            p.stdin.write(json.dumps({"pairs": A2.pairs(), "freeze": freeze_sha, "fake": fake}) + "\n")
            for name, _, sup, _, f, q in rows:
                for part, s, shots, cuts in (("pre", C.support("A"), PRE, [PRE]), ("post", sup, ROWS * LS[-1], [ROWS * x for x in LS])):
                    job = {"id": name, "part": part, "seed": seed(name, part), "shots": shots, "cuts": cuts,
                           "circuit": "" if fake else A2.circuit_text(s, f, 0.01 if part == "pre" else q)}
                    A2._line(jn, {"intent": name, "part": part, "seed": job["seed"], "shots": shots})
                    p.stdin.write(json.dumps(job) + "\n")
                    p.stdin.flush()
                    r = p.stdout.readline()
                    if not r:
                        raise RuntimeError("the sampler ended early")
                    r = json.loads(r)
                    if (r["id"], r["part"], r["rows"]) != (name, part, shots):
                        raise RuntimeError("the sampler answered another job")
                    A2._line(st, r)
                    A2._line(jn, {"confirmed": name, "part": part, "rows": shots, "rows_sha256": r["rows_sha256"]})
            p.stdin.close()
            if p.wait(60):
                raise RuntimeError("the sampler failed")
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(30)


def run(folder, approval):
    limits.enforce(MEMORY, SECONDS)
    prov = verify()
    if approval != prov["freeze_sha256"]:
        raise SystemExit("sampling needs the owner's approval: pass the freeze hash")
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    with open(out / "START.json", "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(prov, sort_keys=True) + "\n")
    # the child is ADAPT2's frozen one; its lock variable carries this study's freeze hash
    draw(out, samples(), prov["freeze_sha256"], {**os.environ, "ADAPT2_APPROVED": approval})
    with open(out / "DONE.json", "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"seconds": round(time.time() - t0), "peak_gb": round(limits.peak_bytes() / 2 ** 30, 2)}) + "\n")


# ------------------------------------------------------------------ analysis
def load(folder, rows):
    d = Path(folder)
    if not (d / "DONE.json").exists():
        raise SystemExit("the run did not finish")
    jn = [json.loads(x) for x in (d / "journal.jsonl").read_text(encoding="utf-8").splitlines()]
    st = [json.loads(x) for x in (d / "stats.jsonl").read_text(encoding="utf-8").splitlines()]
    want = [(r[0], p) for r in rows for p in ("pre", "post")]
    if [(x["intent"], x["part"]) for x in jn[::2] if "intent" in x] != want or \
            [(x["confirmed"], x["part"]) for x in jn[1::2] if "confirmed" in x] != want or len(jn) != 2 * len(want):
        raise RuntimeError("check failed: intents and confirmations")
    if [(x["id"], x["part"]) for x in st] != want:
        raise RuntimeError("check failed: statistics")
    out = {}
    for x, i, c in zip(st, jn[::2], jn[1::2]):
        n = PRE if x["part"] == "pre" else ROWS * LS[-1]
        if not (x["rows"] == i["shots"] == c["rows"] == n and i["seed"] == seed(x["id"], x["part"]) and
                x["rows_sha256"] == c["rows_sha256"] and all(len(s) == 2138 for s in x["sums"])
                and len(x["sums"]) == (1 if x["part"] == "pre" else len(LS))):
            raise RuntimeError("check failed: rows")
        out[x["id"], x["part"]] = [np.array(s) for s in x["sums"]]
    return out


def add_fits(res, data, rules, classes, signs4, log=lambda x: None):
    """Adds to every sample: T (n-scaled, min over q), its q, and whether a weight-4 template beats the named class."""
    for fam, rule in rules.items():
        feats = R.features(fam)
        sg = [Q.burst_signs(x[3], feats) for x in classes]
        s4 = signs4[fam]
        for g in sorted({e["carry"] for e in res}):
            fit = Fit(fam, g)
            cols = [(e, li, e[f"{fam}/L{L}"][0]) for e in res if e["carry"] == g for li, L in enumerate(LS)]
            Z = np.array([FT.means(data[e["name"], "post"][li], ROWS * LS[li])[:rule.k] for e, li, _ in cols]).T
            D = Z - rule.off0[:, None]
            beat = template_scores(rule, s4, g, D) < winner_scores(rule, g, D)
            for c in sorted({x[2] for x in cols}):
                ix = [i for i, x in enumerate(cols) if x[2] == c]
                v, j = smallest(fit.values(sg[c] if c >= 0 else None, Z[:, ix]))
                for i, a, b in zip(ix, v, j):
                    e, li, _ = cols[i]
                    e[f"{fam}/L{LS[li]}/T"] = [float(ROWS * LS[li] * a), QC[b] if c >= 0 else None]
            for i, (e, li, _) in enumerate(cols):
                e[f"{fam}/L{LS[li]}/beaten_by_weight4"] = bool(beat[i])
            log(f"{fam} g={g} done")
    return res


def accepted(e, key, rule, tau):
    """tau: {'R0': .., 'R1': ..}."""
    if rule == "R0":
        return e[key][1] <= tau["R0"]
    ok = e[key + "/T"][0] <= tau["R1"]
    return ok and not e[key + "/beaten_by_weight4"] if rule == "R2" else ok


def taus(res, key):
    cal = [e for e in res if e["group"] == "CAL"]
    return {"R0": A2.threshold([e[key][1] for e in cal]), "R1": A2.threshold([e[key + "/T"][0] for e in cal])}


def counts(rows, key, rule, tau):
    ok = [(e, e[key][0], accepted(e, key, rule, tau)) for e in rows]
    right = sum(a and c == e["truth"] for e, c, a in ok)
    acc = sum(a for _, _, a in ok)
    return {"n": len(ok), "accepted": acc, "right": right, "wrong": acc - right, "accepted_as_OFF": sum(a and c == -1 for _, c, a in ok),
            "named_right": sum(c == e["truth"] for e, c, _ in ok)}


def judge(res, key, rule, tau, drop_q=None):
    """Counts, bounds and criteria. drop_q removes burst samples of that strength (never NULL); tau is unchanged."""
    g = {k: counts([e for e in res if e["group"] == k and (k == "NULL" or e["q"] != drop_q)], key, rule, tau) for k in GROUPS if k != "CAL"}
    b = {"C1": A2.cp(g["IN"]["right"], g["IN"]["n"], "lower"), "C2": A2.cp(g["IN"]["wrong"], g["IN"]["n"], "upper"),
         "C3": A2.cp(g["OUT5"]["accepted"], g["OUT5"]["n"], "upper"), "C3b": A2.cp(g["OUT4"]["accepted"], g["OUT4"]["n"], "upper"),
         "C4": A2.cp(g["NULL"]["wrong"], g["NULL"]["n"], "upper")}
    if rule == "R2":                                              # weight-4 truths are R2's own templates
        del g["OUT4"], b["C3b"]
    lim = {"C2": 0.03, "C3": 0.10, "C3b": 0.10, "C4": 0.05}
    return {"groups": g, "bounds": b, "pass": {k: v >= 0.90 if k == "C1" else v <= lim[k] for k, v in b.items()}}


def table(res):
    out = {}
    for fam in FAMS:
        for L in LS:
            key = f"{fam}/L{L}"
            tau = taus(res, key)
            o = out[key] = {"tau": tau, "theory_tau": float(chi2.ppf(0.99, 120 if fam == "F0" else 2138))}
            for rule in RULES:
                o[rule] = judge(res, key, rule, tau)
                o[rule]["without_q0.008"] = judge(res, key, rule, tau, drop_q=0.008)
                o[rule]["by_q"] = {str(q): {k: counts([e for e in res if e["group"] == k and e["q"] == q], key, rule, tau)
                                            for k in GROUPS if k not in ("CAL", "NULL") and not (rule == "R2" and k == "OUT4")}
                                   for q in A2.TRUE_Q}
            o["T_quantiles"] = {k: [float(v) for v in np.quantile([e[key + "/T"][0] for e in res if e["group"] == k], (0, .05, .5, .95, 1))]
                                for k in GROUPS}
            o["T_at_top_of_grid"] = {k: sum(e[key + "/T"][1] == QC[-1] for e in res if e["group"] == k) for k in GROUPS}
    return out


def reading(t):
    p = t["F1/L1"]["R1"]["pass"]
    return {"family": "F1", "L": 1, "rule": "R1", "pass": p, "evaluable": p["C1"], "SUPPORTED": all(p.values()),
            "reject_line_stops": not (p["C3"] and p["C3b"])}


def check_fits(res, data, rules, classes, rng, only=None):
    """20 samples by the full model (1e-9) and by a brute loop over q; identification by ADAPT2's slow path. only: tests."""
    for i in (only if only is not None else rng.choice(len(res), 20, replace=False)):
        e = res[i]
        fit = Fit("F1", e["carry"])
        for li, L in enumerate(LS):
            z = FT.means(data[e["name"], "post"][li], ROWS * L)
            c, v = A2.slow_classify(rules["F1"], z, e["carry"], ROWS * L)
            if c != e[f"F1/L{L}"][0] or abs(v - e[f"F1/L{L}"][1]) > 1e-8 * max(1, abs(v)):
                raise RuntimeError("check failed: slow identification")
            B = Q.burst_signs(classes[c][3], R.features("F1")) if c >= 0 else None
            best = float("inf")
            for x in slow_values(fit, B, z):
                if x < best:
                    best = x
            if abs(ROWS * L * best - e[f"F1/L{L}/T"][0]) > 1e-9 * ROWS * L * best:
                raise RuntimeError(f"check failed: T {e['name']} L{L}")


def check_zero(fits, classes, rng):
    for g, fit in fits.items():
        for i in rng.choice(len(classes), 3, replace=False):
            B = Q.burst_signs(classes[i][3], R.features("F1"))
            z = Q.model_mean(fit.base, B, 0.01)
            v = fit.values(B, z[:, None])
            if abs(v[4, 0]) > 1e-18 * len(z) or not (np.delete(v[:, 0], 4) > 0).all():
                raise RuntimeError("check failed: zero at exact means")


def analyze(run_folder, folder):
    limits.enforce(MEMORY, SECONDS)
    prov = verify()
    start = json.loads((Path(run_folder) / "START.json").read_text(encoding="utf-8"))
    if start["freeze_sha256"] != prov["freeze_sha256"]:
        raise SystemExit("the run was made under another freeze")
    rows, classes = samples(), A1.classes_in()
    data = load(run_folder, rows)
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
        SA.check_cov(R.features("F1"))
        rng = np.random.default_rng(20261125)
        check_zero({1.0: Fit("F1", 1.0)}, classes, rng)
        rules, carry = {f: A2.Rule(f, classes) for f in FAMS}, A2.Carry()
        res = A2.score_all(rows, data, rules, carry, classes)
        log("identified")
        add_fits(res, data, rules, classes, {f: design4_signs(R.features(f)) for f in FAMS}, log)
        check_fits(res, data, rules, classes, rng)
        log("checks passed")
    except RuntimeError as err:
        write("CHECK_FAILED.json", {"error": str(err), **prov})
        raise
    t = table(res)
    for name, obj in (("SAMPLES.json", res), ("TABLE.json", t), ("READING.json", reading(t)), ("PROVENANCE.json", prov)):
        write(name, obj)
    log(f"done peak_gb {limits.peak_bytes() / 2 ** 30:.2f}")


def timing():
    """Random feature vectors; one carried background; model structure only."""
    limits.enforce(MEMORY, SECONDS)
    cls, rng = A1.classes_in(), np.random.default_rng(0)
    fit = Fit("F1", 1.0)
    Z = fit.mu0[:, None] + 0.02 * rng.normal(size=(len(fit.mu0), 2))
    three = [c for c in cls if c[1] == 3]
    t = time.time()
    for i in rng.choice(len(three), 15, replace=False):
        fit.values(Q.burst_signs(three[i][3], R.features("F1")), Z)
    s = (time.time() - t) / 15
    n = 2 * sum(GROUPS.values())
    t = time.time()
    SA.dist(Q.model_cov(fit.base, Q.burst_signs(three[0][3], R.features("F1")), 0.01), Z)
    doc = {"note": "random feature vectors", "seconds_per_named_class": round(s, 3), "plain_seconds_per_q": round(time.time() - t, 3),
           "worst_case_groups": n, "worst_case_minutes": round(n * s / 60, 1), "peak_gb": round(limits.peak_bytes() / 2 ** 30, 2)}
    (ROOT / "TIMING_B.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(doc)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["time"]:
        timing()
    elif a[:1] == ["freeze"]:
        freeze()
    elif a[:1] == ["run"] and len(a) == 4 and a[2] == "--approve":
        run(a[1], a[3])
    elif a[:1] == ["analyze"] and len(a) == 3:
        analyze(a[1], a[2])
    else:
        raise SystemExit(__doc__)
