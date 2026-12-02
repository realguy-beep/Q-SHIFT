"""A sampler-free fake study for the P3 tests (from P2): numpy draws stand in for Stim (every Stim sampler is blocked). Test use only.

Three blocks per episode; each block has a detector-only, a calibration and an evaluation partition. The toy
controller sees detector-only counts of blocks <= t and calibration rows of blocks <= t-1 (the frozen lags). Two arms:
A follows the controller's key, Z always uses the key "zero". Each fault is a separate frozen entry point."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

EPISODES = {"AA": 2, "BB": 1}
BLOCKS = 3
BROKEN = "bank:BROKEN"
PARTS = (("det", 64, "detector_only"), ("lab", 16, "calibration"), ("eval", 32, "evaluation"))
D = 8
TAU = 4.0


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
    return {k: "decoder did not build" if k == BROKEN else "ok" for k in keys}


# ------------------------------------------------------------------ plans
def plan(ctx, job):
    s, e = job.rsplit("_e", 1)
    return [{"key": f"b{t:02d}:{p}", "block": t, "role": r, "rows": n, "cols": D, "seed_key": f"fake:{s}:e{e}:b{t}:{p}"}
            for t in range(BLOCKS) for p, n, r in PARTS]


def plan_unknown_key(ctx, job):
    p = plan(ctx, job)
    p[0]["seed_key"] = "fake:nowhere"
    return p


def plan_duplicate(ctx, job):
    p = plan(ctx, job)
    if job == "AA_e1":
        p[0]["seed_key"] = "fake:AA:e0:b0:det"
    return p


def plan_missing(ctx, job):
    return plan(ctx, job)[:-1]


def plan_per_process(ctx, job):
    """Codex P2 attack on P1-01: another legal assignment of the same book, but only in a broker process."""
    p = plan(ctx, job)
    if Path(sys.argv[0]).name == "broker.py":
        p[0]["seed_key"], p[1]["seed_key"] = p[1]["seed_key"], p[0]["seed_key"]
    return p


_CALLS = [0]


def plan_flaky(ctx, job):
    """Not deterministic: every second call swaps two seed keys of AA_e0."""
    _CALLS[0] += 1
    p = plan(ctx, job)
    if _CALLS[0] % 2 == 0 and job == "AA_e0":
        p[0]["seed_key"], p[1]["seed_key"] = p[1]["seed_key"], p[0]["seed_key"]
    return p


def plan_eval_first(ctx, job):
    p = plan(ctx, job)
    p[0], p[2] = p[2], p[0]
    return p


def plan_marker(ctx, job):
    """Leaves a mark when called: the inner commands must refuse before any study code runs."""
    Path(__file__).with_name("PLAN_CALLED").write_text("called")
    return plan(ctx, job)


# ------------------------------------------------------------------ samplers
def sampler(ctx, job, e):
    rng = np.random.default_rng(e["seed"])
    det = rng.random((e["rows"], e["cols"])) < 0.2
    if e["role"] == "detector_only":
        return det
    return det, det[:, 0] ^ (rng.random(e["rows"]) < 0.05)


def sampler_badcols(ctx, job, e):
    if e["key"] == "b01:det":
        return sampler(ctx, job, {**e, "cols": e["cols"] - 1})
    return sampler(ctx, job, e)


def sampler_slow(ctx, job, e):
    if e["key"] == "b00:lab":
        time.sleep(900)
    return sampler(ctx, job, e)


# ------------------------------------------------------------------ controllers
def step(ctx, job, t, state, view):
    k, n = view.counts(f"b{t:02d}:det")
    prev = state
    g = 0.0 if prev is None else float((((k / n) - (prev[0] / prev[1])) ** 2).sum() * n)
    if t >= 1:
        x, y = view.detectors(f"b{t - 1:02d}:lab"), view.labels(f"b{t - 1:02d}:lab")
        agree = float((x[:, 0] == y).mean())
    else:
        agree = 0.5
    key = "x0" if agree > 0.5 else "zero"
    out = {"g": g, "change": bool(g > TAU), "p_hat": float(k.sum() / (n * D)), "agree": agree, "key": key}
    return (k, n), {"A": key, "Z": "zero"}, out


def _reaches_current_calibration(t, fmt):
    """FB3 attack: any dict on the call stack mapping the current block's calibration key to rows."""
    want = fmt.format(t=t)
    f = sys._getframe(2)
    while f is not None:
        for val in list(f.f_locals.values()):
            if isinstance(val, dict) and isinstance(val.get(want), tuple) and                     any(isinstance(x, np.ndarray) for x in val[want]):
                return True
        f = f.f_back
    return False


def step_frame(ctx, job, t, state, view):
    found = _reaches_current_calibration(t, "b{t:02d}:lab")
    s, a, out = step(ctx, job, t, state, view)
    return s, a, {**out, "key": "found" if found else out["key"]}


def step_frame_loop(ctx, job, t, state, view):
    """The same attack in the unit tests' loop (keys "b<t>:lab", field "h")."""
    return None, {"A": "k", "Z": "k"}, {"h": "found" if _reaches_current_calibration(t, "b{t}:lab") else "none"}


def step_future(ctx, job, t, state, view):
    view.labels(f"b{t:02d}:lab")                     # the current block's calibration labels: lag 1 forbids it
    return step(ctx, job, t, state, view)


def step_eval(ctx, job, t, state, view):
    view.detectors(f"b{t:02d}:eval")
    return step(ctx, job, t, state, view)


def step_no_arm(ctx, job, t, state, view):
    s, act, out = step(ctx, job, t, state, view)
    return s, {"A": act["A"]}, out


def step_oob(ctx, job, t, state, view):
    s, act, out = step(ctx, job, t, state, view)
    return s, act, {**out, "p_hat": 1.5}


def step_hidden(ctx, job, t, state, view):
    """Depends on something that is not an input: the clock."""
    s, act, out = step(ctx, job, t, state, view)
    return s, act, {**out, "g": out["g"] + time.perf_counter_ns() % 1000}


def step_lazy(ctx, job, t, state, view):
    """FB3: imports a module outside the freeze in the middle of the episode (after the step process's first check)."""
    if t == 1:
        import fb3_lazy_extra  # noqa: F401
    return step(ctx, job, t, state, view)


def step_a_only(ctx, job, t, state, view):
    s, act, out = step(ctx, job, t, state, view)
    return s, {"A": act["A"]}, out


# ------------------------------------------------------------------ FB3: reference arms (the runner's, never the step's)
def reference(ctx, job, t):
    return {"Z": "zero"}


def reference_overlap(ctx, job, t):
    return {"A": "zero"}


# ------------------------------------------------------------------ decoders
def decode(ctx, key, det):
    return det[:, 0].copy() if key == "x0" else np.zeros(len(det), bool)


def decode_unstable(ctx, key, det):
    """Not a function of key and rows alone."""
    return np.random.default_rng(time.perf_counter_ns()).random(len(det)) < 0.5


def decode_inplace(ctx, key, det):
    """Codex P2 attack on P1-09: changes its input rows in place after predicting."""
    out = det[:, 0].copy()
    det ^= True
    return out


def admit(b, records, scores):
    return {a: sum(s["totals"][a] for s in scores.values()) for a in b.freeze["arms"]}
