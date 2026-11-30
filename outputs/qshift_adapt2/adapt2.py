"""ADAPT2 (PROTOCOL_ADAPT2.md).

  python adapt2.py freeze
  python adapt2.py run <new folder> --approve <sha256 of ADAPT2_FREEZE.json>    # SAMPLES; owner approval only
  python adapt2.py analyze <run folder> <new folder>
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from math import ceil
from pathlib import Path

import numpy as np
from scipy.stats import beta

ROOT = Path(__file__).resolve().parent
A1DIR = ROOT.parent / "qshift_adapt1"
for _p in (A1DIR, ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import adapt1 as A1  # noqa: E402,I001  (blocks every sampler in this process)
import features as FT  # noqa: E402
import limits  # noqa: E402
import model as R  # noqa: E402
import rob1 as RB  # noqa: E402
from model import C, Q, S, m  # noqa: E402
import ident1 as I  # noqa: E402

REPO = I.REPO
FREEZE = ROOT / "ADAPT2_FREEZE.json"
OWN = ("PROTOCOL_ADAPT2.md", "features.py", "sampler_child.py", "adapt2.py", "tests/test_adapt2.py")
CARRY = (0.85, 0.90, 0.95, 1.00, 1.05, 1.10, 1.15)
CAND_Q = (0.005, 0.0075, 0.01, 0.0125, 0.015, 0.02)
TRUE_F = (0.94, 0.98, 1.03, 1.07)
TRUE_Q = (0.008, 0.010, 0.013)
PRE, ROWS, LS = 12_000, 2_000, (1, 2)
FAMS = ("F0", "F1")
MEMORY, SECONDS = 8 << 30, 3600
ND = 120


# ------------------------------------------------------------------ samples
def h(*a):
    return int.from_bytes(hashlib.sha256(":".join(map(str, a)).encode()).digest()[:8], "big")


def seed(name, part):
    v = h("qshift-adapt2", name, part) >> 2
    if v < 2 ** 32:
        raise AssertionError("seed too small")
    return v


def samples():
    """[(name, group, support or None, class signature or None, f, q)]; HELD and X09 never appear."""
    cls = A1.classes_in()
    x09 = A1.x09_signature()
    seen = [x for x in cls if x[0] == "SEEN" and x[3] != x09]
    design = [x for x in cls if x[0] == "DESIGN_1_3"]
    four = [x for x in I.targets("F1") if x[0] == "DESIGN" and x[1] == 4]
    sp = S.split()
    if any(sp[x[3]] == "HELD" for x in seen + design + four):
        raise AssertionError("HELD must stay closed")
    rows = []

    def add(name, group, sup, sig, q=None):
        rows.append((name, group, sup, sig, TRUE_F[h(name, "f") % len(TRUE_F)], q if q else TRUE_Q[h(name, "q") % len(TRUE_Q)]))
    for x in seen:
        for u in range(5):
            add(f"CAL-{'_'.join(map(str, x[2]))}-{u}", "CAL", x[2], x[3])
    for x in design:
        add(f"IN-{'_'.join(map(str, x[2]))}", "IN", x[2], x[3])
    for x in four:
        add(f"OUT-{'_'.join(map(str, x[2]))}", "OUT", x[2], x[3])
    sig_a = R.bank_signatures()["A"]
    for u in range(100):
        add(f"NULL-OFF-{u}", "NULL", None, None)
        add(f"NULL-A-{u}", "NULL", tuple(C.support("A")), sig_a, 0.01)
    if Counter(r[1] for r in rows) != {"CAL": 415, "IN": 418, "OUT": 764, "NULL": 200}:
        raise AssertionError("sample counts")
    sd = [seed(r[0], p) for r in rows for p in ("pre", "post")]
    if len(set(sd)) != len(sd):
        raise AssertionError("seed collision")
    return rows


def circuit_text(sup, f, q):
    p = round(f * C.P0, 10)
    sp = C.spec(gate_p=p, measurement_p=p)
    return str(m.build_candidate_circuit(sp, q, tuple(sup)) if sup else m.build_base_circuit(sp))


def pairs():
    return [list(f) for f in R.features("F1") if len(f) == 2]


# ------------------------------------------------------------------ the rule
class Rule:
    """Precomputed at every carried background. Features F1 are 120 singles then the pairs; F0 is the first 120."""

    def __init__(self, fam, classes):
        feats = R.features(fam)
        self.k = len(feats)
        base0 = A1.base_at(feats, 1.0)
        self.off0 = Q.model_mean(base0)
        solve = Q.Solver(Q.model_cov(base0)).solve
        signs = [Q.burst_signs(x[3], feats) for x in classes]
        self.cls = np.array([-1] + [i for i in range(len(classes)) for _ in CAND_Q])
        self.a, self.W, self.mu = {}, {}, {}
        for g in CARRY:
            base = A1.base_at(feats, g)
            mu = [Q.model_mean(base)] + [Q.model_mean(base, B, q) for B in signs for q in CAND_Q]
            mu = np.array(mu) - self.off0
            self.mu[g] = mu
            self.W[g] = solve(mu.T)
            self.a[g] = np.einsum("ij,ji->i", mu, self.W[g])
        self.solve = solve

    def classify(self, z, g, n):
        """-> (class index or -1 for OFF, n * score of the winner)."""
        d = z[:self.k] - self.off0
        s = self.a[g] - 2 * (self.W[g].T @ d)                              # up to d' S0^-1 d
        c = int(s.argmin())
        e = d - self.mu[g][c]
        return int(self.cls[c]), float(n * (e @ self.solve(e[:, None])[:, 0]))


class Carry:
    """p-hat from firing counts before the change, with state A identified."""

    def __init__(self):
        feats = R.features("F0")
        B = Q.burst_signs(R.bank_signatures()["A"], feats)
        self.rate = {g: (1 - Q.model_mean(A1.base_at(feats, g), B, 0.01)) / 2 for g in CARRY}

    def pick(self, k, n):
        best = {}
        for g, r in self.rate.items():
            q = np.clip(k / n, 1e-12, 1 - 1e-12)
            best[g] = float((k * np.log(q / r) + (n - k) * np.log((1 - q) / (1 - r))).sum())
        return min(CARRY, key=lambda g: (best[g], CARRY.index(g)))


def slow_classify(rule, z, g, n):
    """Second path for the check: explicit differences and a fresh solve."""
    d = z[:rule.k] - rule.off0
    E = (d - rule.mu[g]).T
    v = (E * rule.solve(E)).sum(axis=0)
    c = int(v.argmin())
    return int(rule.cls[c]), float(n * v[c])


# ------------------------------------------------------------------ freeze
def files():
    return sorted(set(I.files()) | {(ROOT / f).relative_to(REPO).as_posix() for f in OWN} |
                  {(A1DIR / f).relative_to(REPO).as_posix() for f in ("ADAPT1_FREEZE.json", "ADAPT1_RESULTS.md")})


def sample_hash():
    return hashlib.sha256(json.dumps([[a, b, c and list(c), f, q] for a, b, c, _, f, q in samples()]).encode()).hexdigest()


def deps_ok():
    return A1.rob_ok() and all(I.sha(REPO / f) == v for f, v in json.loads(A1.FREEZE.read_text(encoding="utf-8"))["files"].items())


def freeze():
    if not deps_ok():
        raise SystemExit("an earlier study differs from its freeze")
    doc = {"schema": "qshift-adapt2-freeze-1", "files": {f: I.sha(REPO / f) for f in files()}, "runtime": I.runtime(),
           "samples_sha256": sample_hash(), "carry": CARRY, "cand_q": CAND_Q, "true_f": TRUE_F, "true_q": TRUE_Q}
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
def _line(f, obj):
    f.write(json.dumps(obj, sort_keys=True) + "\n")
    f.flush()
    os.fsync(f.fileno())


def draw(out, rows, freeze_sha, env, fake=False):
    """One child, one job at a time. Intent is durable before a job is sent, confirmation before the next. No retries."""
    with open(out / "journal.jsonl", "x", encoding="utf-8", newline="\n") as jn, \
            open(out / "stats.jsonl", "x", encoding="utf-8", newline="\n") as st, open(out / "child.log", "xb") as log:
        p = subprocess.Popen([sys.executable, "-B", str(ROOT / "sampler_child.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=log, env=env, text=True, cwd=ROOT)
        try:
            p.stdin.write(json.dumps({"pairs": pairs(), "freeze": freeze_sha, "fake": fake}) + "\n")
            for name, _, sup, _, f, q in rows:
                for part, s, shots, cuts in (("pre", C.support("A"), PRE, [PRE]), ("post", sup, ROWS * LS[-1], [ROWS * x for x in LS])):
                    job = {"id": name, "part": part, "seed": seed(name, part), "shots": shots, "cuts": cuts,
                           "circuit": "" if fake else circuit_text(s, f, 0.01 if part == "pre" else q)}
                    _line(jn, {"intent": name, "part": part, "seed": job["seed"], "shots": shots})
                    p.stdin.write(json.dumps(job) + "\n")
                    p.stdin.flush()
                    r = p.stdout.readline()
                    if not r:
                        raise RuntimeError("the sampler ended early")
                    r = json.loads(r)
                    if (r["id"], r["part"], r["rows"]) != (name, part, shots):
                        raise RuntimeError("the sampler answered another job")
                    _line(st, r)
                    _line(jn, {"confirmed": name, "part": part, "rows": shots, "rows_sha256": r["rows_sha256"]})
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
                x["rows_sha256"] == c["rows_sha256"] and all(len(s) == 2138 for s in x["sums"])):
            raise RuntimeError("check failed: rows")
        out[x["id"], x["part"]] = [np.array(s) for s in x["sums"]]
    return out


def cp(k, n, side):
    """Exact one-sided 95% bound."""
    if side == "lower":
        return 0.0 if k == 0 else float(beta.ppf(0.05, k, n - k + 1))
    return 1.0 if k == n else float(beta.ppf(0.95, k + 1, n - k))


def threshold(values):
    v = np.sort(np.asarray(values, float))
    i = ceil(0.99 * (len(v) + 1))
    if i > len(v):
        raise ValueError("too few calibration samples")
    return float(v[i - 1])


def score_all(rows, data, rules, carry, classes):
    sig = [x[3] for x in classes]
    res = []
    for name, group, sup, s, f, q in rows:
        g = carry.pick(data[name, "pre"][0][:ND], PRE)
        truth = -1 if s is None else sig.index(s) if s in sig else -2      # -2: outside the catalogue
        e = {"name": name, "group": group, "weight": len(sup) if sup else 0, "f": f, "q": q, "carry": g, "truth": truth}
        for fam, rule in rules.items():
            for li, L in enumerate(LS):
                n = ROWS * L
                c, v = rule.classify(FT.means(data[name, "post"][li], n), g, n)
                e[f"{fam}/L{L}"] = [c, v]
        res.append(e)
    return res


def table(res):
    out = {}
    for fam in FAMS:
        for L in LS:
            key = f"{fam}/L{L}"
            tau = threshold([e[key][1] for e in res if e["group"] == "CAL"])
            o = out[key] = {"tau": tau}

            def grp(g):
                return [(e, e[key][0], e[key][1] <= tau) for e in res if e["group"] == g]
            a = grp("IN")
            right, wrong = sum(ok and c == e["truth"] for e, c, ok in a), sum(ok and c != e["truth"] for e, c, ok in a)
            o["IN"] = {"n": len(a), "right": right, "wrong": wrong, "rejected": len(a) - right - wrong,
                       "right_without_reject_rule": sum(c == e["truth"] for e, c, _ in a),
                       "right_by_weight": {str(w): [sum(ok and c == e["truth"] for e, c, ok in a if e["weight"] == w),
                                                    sum(e["weight"] == w for e, _, _ in a)] for w in (1, 2, 3)}}
            for nm, vals in (("f", TRUE_F), ("q", TRUE_Q)):
                o["IN"][f"right_by_{nm}"] = {str(v): [sum(ok and c == e["truth"] for e, c, ok in a if e[nm] == v),
                                                      sum(e[nm] == v for e, _, _ in a)] for v in vals}
            # OFF counts as "no burst", which is also wrong for a burst outside the catalogue
            b = grp("OUT")
            acc = sum(ok for _, _, ok in b)
            o["OUT"] = {"n": len(b), "accepted": acc, "accepted_as_OFF": sum(ok and c == -1 for _, c, ok in b)}
            n_ = grp("NULL")
            bad = sum(ok and c != e["truth"] for e, c, ok in n_)
            o["NULL"] = {"n": len(n_), "wrong_accepted": bad, "rejected": sum(not ok for _, _, ok in n_)}
            o["C1"] = cp(right, len(a), "lower")
            o["C2"] = cp(wrong, len(a), "upper")
            o["C3"] = cp(acc, len(b), "upper")
            o["C4"] = cp(bad, len(n_), "upper")
            o["pass"] = {"C1": o["C1"] >= 0.90, "C2": o["C2"] <= 0.03, "C3": o["C3"] <= 0.10, "C4": o["C4"] <= 0.05}
    return out


def reading(t):
    p = t["F1/L1"]["pass"]
    inn, opn = p["C1"] and p["C2"] and p["C4"], p["C3"]
    return {"IN_SUPPORTED": inn, "OPEN_SET_SUPPORTED": opn, "supports_fast_identification": inn and opn,
            "carry": "fixed before sampling"}


def analyze(run_folder, folder):
    limits.enforce(MEMORY, SECONDS)
    prov = verify()
    start = json.loads((Path(run_folder) / "START.json").read_text(encoding="utf-8"))
    if start["freeze_sha256"] != prov["freeze_sha256"]:
        raise SystemExit("the run was made under another freeze")
    rows, classes = samples(), A1.classes_in()
    data = load(run_folder, rows)
    rules, carry = {f: Rule(f, classes) for f in FAMS}, Carry()
    res = score_all(rows, data, rules, carry, classes)
    for i in range(0, len(rows), len(rows) // 20)[:20]:
        e = res[i]
        for L in LS:
            z = FT.means(data[e["name"], "post"][L - 1], ROWS * L)
            c, v = slow_classify(rules["F1"], z, e["carry"], ROWS * L)
            if c != e[f"F1/L{L}"][0] or abs(v - e[f"F1/L{L}"][1]) > 1e-8 * max(1, abs(v)):
                raise RuntimeError("check failed: slow path")
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=False)
    t = table(res)
    for name, obj in (("SAMPLES.json", res), ("TABLE.json", t), ("READING.json", reading(t)), ("PROVENANCE.json", prov)):
        with open(out / name, "x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(obj, sort_keys=True, default=float) + "\n")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["freeze"]:
        freeze()
    elif a[:1] == ["run"] and len(a) == 4 and a[2] == "--approve":
        run(a[1], a[3])
    elif a[:1] == ["analyze"]:
        analyze(a[1], a[2])
    else:
        raise SystemExit(__doc__)
