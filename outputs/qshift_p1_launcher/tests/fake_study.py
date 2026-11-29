"""A sampler-free fake study for the launcher tests: numpy draws stand in for Stim. Test use only.

Every Stim sampler is blocked when this module is imported. Each block draws a detector-only, a calibration and an
evaluation partition through the ledger and the role-labelled row archive; two toy arms predict. A toy controller
records one traced decision per block, and `replay` re-runs it on the archive."""
from __future__ import annotations

import numpy as np

EPISODES = {"AA": 2, "BB": 1}
BLOCKS = 3
BROKEN = "bank:BROKEN"
PARTS = (("det", 64, "detector_only"), ("lab", 16, "calibration"), ("eval", 32, "evaluation"))
D = 8
ARMS = ("A", "Z")
TAU = 4.0
DECISIONS = {"control": {"g": [0, 1000000], "p_hat": [0.0, 1.0], "agree": [0.0, 1.0]}}


def _block_stim():
    try:
        import stim
    except ImportError:
        return

    def no(*a, **k):
        raise AssertionError("stim sampler used")
    stim.Circuit.compile_detector_sampler = no
    stim.Circuit.compile_sampler = no
    stim.DetectorErrorModel.compile_sampler = no


_block_stim()


def episodes():
    return dict(EPISODES)


def seed_keys(eps):
    return [f"fake:{s}:e{e}:b{t}:{p}" for s, n in eps.items() for e in range(n) for t in range(BLOCKS) for p, _, _ in PARTS]


def preflight(keys):
    """A fixed key 'builds' unless it is BROKEN; each is exercised on a fixed fixture."""
    out = {}
    for k in keys:
        x = np.random.default_rng(0).random(16) < 0.5
        out[k] = "decoder did not build" if k == BROKEN else ("ok" if x.size == 16 else "fixture failed")
    return out


def _seeds(ctx, name):
    import study_p1 as S
    s, e = name.rsplit("_e", 1)
    seeds = S.frozen_json(ctx, "seeds")["seeds"]
    return s, int(e), {f"b{t:02d}:{p}": seeds[f"fake:{s}:e{e}:b{t}:{p}"] for t in range(BLOCKS) for p, _, _ in PARTS}


def plan(ctx, name):
    """The frozen draw plan: {key: [seed, rows, role]}."""
    sd = _seeds(ctx, name)[2]
    return {f"b{t:02d}:{p}": [sd[f"b{t:02d}:{p}"], n, r] for t in range(BLOCKS) for p, n, r in PARTS}


def _det(seed, rows):
    return np.random.default_rng(seed).random((rows, D)) < 0.2


def _lab(seed, rows):
    rng = np.random.default_rng(seed)
    det = rng.random((rows, D)) < 0.2
    return det, det[:, 0] ^ (rng.random(rows) < 0.05)


def _step(k, n, prev, cal_det, cal_lab):
    """The toy controller for one block: a change statistic on ordered counts, a rate estimate, a calibration score
    and a key. Detector-only counts and calibration rows only."""
    g = 0.0 if prev is None else float((((k / n) - (prev[0] / prev[1])) ** 2).sum() * n)
    agree = float((cal_det[:, 0] == cal_lab).mean())
    return {"g": g, "change": bool(g > TAU), "p_hat": float(k.sum() / (n * D)), "agree": agree,
            "key": "A" if agree > 0.5 else "Z"}


def replay(ctx, name, inp):
    import replay as RP
    tr, prev = RP.Trace(), None
    for t in range(BLOCKS):
        k, n = inp.counts(f"b{t:02d}:det")
        tr.add(t, "control", **_step(k, n, prev, inp.detectors(f"b{t:02d}:lab"), inp.labels(f"b{t:02d}:lab")))
        prev = (k, n)
    return tr.items


def job(ep, name, fault=None):
    import study_p1 as S
    s, e, _ = _seeds(ep.context, name)
    import replay as RP
    rows = S.draws(ep, plan(ep.context, name))
    tr, prev = RP.Trace(), None
    ep.sampling_intent()
    for t in range(BLOCKS):
        k = f"b{t:02d}"
        if fault == "unplanned" and t == 1:
            rows.draws.draw("b99:det", _det)
        if fault == "badshape" and t == 1:
            rows.detectors(f"{k}:det", lambda seed, n: _det(seed, n - 1))
        rows.detectors(f"{k}:det", _det)
        if fault == "slow" and t == 0:          # a stalled job after its first draw: the guard's time limit
            import time
            time.sleep(900)
        if fault == "hog" and t == 0:           # more memory than the guard allows, after its first draw
            bytearray(16 << 30)
        if fault == "double" and t == 1:
            rows.detectors(f"{k}:det", _det)
        cal_det, cal_lab = rows.labelled(f"{k}:lab", _lab)
        x = rows.evaluation(f"{k}:eval", _lab)
        cnt = rows.counts(f"{k}:det")
        out = _step(*cnt, prev, cal_det, cal_lab)
        prev = cnt
        if fault == "peek" and t == 1:          # the decision also uses the evaluation labels
            out["g"] += float(rows._lab[f"{k}:eval"].sum())
        if fault == "oob" and t == 1:           # an estimate outside its declared range
            out["p_hat"] = 1.5
        if fault == "nan" and t == 1:
            out["g"] = float("nan")
        if fault == "undeclared" and t == 1:
            tr.add(t, "secret", x=1)
        tr.add(t, "control", **out)
        for arm in ARMS:
            if fault == "skip_arm" and arm == "Z" and t == 2:
                continue
            rows.predict(f"{k}:eval", arm, x[:, 0] if arm == "A" else np.zeros(len(x), bool))
    used = rows.draws.finish()
    ep.sampling_confirmed(used)
    raw, meta = rows.finish(ARMS)
    if fault == "tamper":
        meta["errors"]["b00:eval"]["A"] += 1
    if fault == "retrace":                      # a recorded decision that the controller did not make
        tr.items[1]["output"]["change"] = not tr.items[1]["output"]["change"]
    if fault == "recount":
        meta["counts"]["b00:det"]["k"][0] += 1
    ep.commit({"schedule": s, "episode": e, "seeds": used, "draws": rows.draws.done, "evidence": meta,
               "trace": tr.items}, raw)


def job_double(ep, name):
    job(ep, name, "double")


def job_badshape(ep, name):
    job(ep, name, "badshape")


def job_unplanned(ep, name):
    job(ep, name, "unplanned")


def job_tamper(ep, name):
    job(ep, name, "tamper")


def job_skip_arm(ep, name):
    job(ep, name, "skip_arm")


def job_slow(ep, name):
    job(ep, name, "slow")


def job_hog(ep, name):
    job(ep, name, "hog")


def job_peek(ep, name):
    job(ep, name, "peek")


def job_oob(ep, name):
    job(ep, name, "oob")


def job_nan(ep, name):
    job(ep, name, "nan")


def job_undeclared(ep, name):
    job(ep, name, "undeclared")


def job_retrace(ep, name):
    job(ep, name, "retrace")


def job_recount(ep, name):
    job(ep, name, "recount")


def job_sneaky(ep, name):
    """Imports a module from outside the repository before its first draw."""
    import sys
    from pathlib import Path
    sys.path.append(str(Path(ep.context["repo"]).parent / "outside"))
    import sneaky  # noqa: F401
    job(ep, name)


def admit(b, episodes):
    from strict import loads, need
    out = []
    for nm in b.jobs:
        r = loads(episodes[nm][0])
        s, e, sd = _seeds(b.context, nm)
        need((r["schedule"], r["episode"], r["seeds"]) == (s, e, sd), f"{nm}: record")
        out.append(r)
    return out
