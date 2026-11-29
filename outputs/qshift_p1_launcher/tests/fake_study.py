"""A sampler-free fake study for the launcher tests: numpy draws stand in for Stim. Test use only.

Every Stim sampler is blocked when this module is imported."""
from __future__ import annotations

import io

import numpy as np

EPISODES = {"AA": 2, "BB": 1}
BLOCKS = 3
BROKEN = "bank:BROKEN"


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
    return [f"fake:{s}:e{e}:b{t}" for s, n in eps.items() for e in range(n) for t in range(BLOCKS)]


def preflight(keys):
    """A fixed key 'builds' unless it is BROKEN; each is exercised on a fixed fixture."""
    out = {}
    for k in keys:
        x = np.random.default_rng(0).random(16) < 0.5
        out[k] = "decoder did not build" if k == BROKEN else ("ok" if x.size == 16 else "fixture failed")
    return out


ROWS = 64


def _seeds(ctx, name):
    import study_p1 as S
    s, e = name.rsplit("_e", 1)
    seeds = S.frozen_json(ctx, "seeds")["seeds"]
    return s, int(e), {f"b{t:02d}": seeds[f"fake:{s}:e{e}:b{t}"] for t in range(BLOCKS)}


def plan(ctx, name):
    """The frozen draw plan: {key: [seed, rows]}."""
    return {k: [v, ROWS] for k, v in _seeds(ctx, name)[2].items()}


def _sample(seed, rows):
    return np.random.default_rng(seed).random(rows) < 0.1


def job(ep, name, fault=None):
    import study_p1 as S
    s, e, _ = _seeds(ep.context, name)
    dr = S.draws(ep, plan(ep.context, name))
    ep.sampling_intent()
    bits = {}
    for t in range(BLOCKS):
        k = f"b{t:02d}"
        if fault == "unplanned" and t == 1:
            dr.draw("b99", _sample)
        if fault == "badshape" and t == 1:
            dr.draw(k, lambda seed, rows: _sample(seed, rows - 1))
        bits[k] = np.packbits(dr.draw(k, _sample))
        if fault == "double" and t == 1:
            dr.draw(k, _sample)
    used = dr.finish()
    ep.sampling_confirmed(used)
    buf = io.BytesIO()
    np.savez_compressed(buf, **bits)
    ep.commit({"schedule": s, "episode": e, "seeds": used, "draws": dr.done}, buf.getvalue())


def job_double(ep, name):
    job(ep, name, "double")


def job_badshape(ep, name):
    job(ep, name, "badshape")


def job_unplanned(ep, name):
    job(ep, name, "unplanned")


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
