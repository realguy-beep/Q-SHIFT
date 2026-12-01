"""Step D' decode jobs (DEV_PROTOCOL.md). No sampling: every job reads target-80 shots of the same mode.

Modes: dev (target-80 Step D shots; needs DEV_AUTHORIZATION.json), rehearse (target-80 rehearsal shots; not data),
fake (a target-80 fake-sampler run; pipeline test). Every output is written once; reruns are refused.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
for p in (str(ROOT), str(ROOT.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)
import dc_contract as K  # noqa: E402
import dev_jobs as TJ  # noqa: E402  (target-80 jobs: shot archives, records, write_once)
import decoders as TD  # noqa: E402  (target-80 decoders: matching arms)

write_once = TJ.write_once


def dirs(mode: str, base: Path | None = None):
    """-> (work dir for arrays, record dir) for this study."""
    if mode not in TJ.MODES:
        raise ValueError(mode)
    if base is None:
        base = ROOT / "work" / mode
        rec = ROOT / "results" / "dev_json" if mode == "dev" else base / "json"
    else:
        rec = base / "json"
    return base, rec


def bits(path: Path, key: str, n: int) -> np.ndarray:
    with np.load(path) as z:
        return np.unpackbits(z[key])[:n].astype(bool)


def source_shots(mode: str, cond: str, qi: int, src: Path | None = None):
    """Target-80 shots for (cond, q), checked against the recorded seed and archive SHA-256. -> (det, y, sample record)."""
    swork, srec = TJ.dirs(mode, src)
    stem = f"{cond}_q{qi}"
    s = json.loads((srec / f"{stem}_sample.json").read_text(encoding="utf-8"))
    if s["seed"] != TJ.seed_for(mode, cond, qi):
        raise RuntimeError(f"seed mismatch {stem}")
    if hashlib.sha256((swork / f"{stem}_shots.npz").read_bytes()).hexdigest() != s["shots_sha256"]:
        raise RuntimeError(f"{stem} target-80 shot archive changed")
    det, y = TJ.load_shots(swork, stem)
    return det, y, s


def decode(mode: str, cond: str, qi: int, name: str, prior, base: Path | None = None, src: Path | None = None) -> dict:
    if mode == "dev" and not (ROOT / "DEV_AUTHORIZATION.json").exists():
        raise SystemExit("Step D' decoding is not authorized (DEV_AUTHORIZATION.json missing)")
    work, rec_dir = dirs(mode, base)
    work.mkdir(parents=True, exist_ok=True)
    tag = f"{cond}_q{qi}_{name}" + ("" if prior is None else f"_{prior:.4f}")
    out = rec_dir / f"{tag}.json"
    if out.exists():
        raise SystemExit(f"{out.name} exists; refusing to rerun")
    det, y, s = source_shots(mode, cond, qi, src)
    if name == "tuned":
        fn = TD.matching_arms(cond)["tuned"]
    else:
        from dc_decoders import build
        fn = build(cond, name, prior)
    t = time.perf_counter()
    err = fn(det) != y
    sec = time.perf_counter() - t
    rec = {"cond": cond, "qi": qi, "name": name, "prior": prior, "mode": mode, "shots": int(len(y)),
           "errors": int(err.sum()), "ms_per_shot": 1000 * sec / len(y), "source_shots_sha256": s["shots_sha256"]}
    if name == "tuned":  # environment check: must equal target-80's tuned error bits on the same shots
        swork, _ = TJ.dirs(mode, src)
        ref = bits(swork / f"{cond}_q{qi}_match_errbits.npz", "tuned", len(y))
        if not np.array_equal(ref, err):
            raise RuntimeError(f"{tag}: tuned predictions differ from target-80 (environment mismatch)")
        rec["equals_target80"] = True
    np.savez_compressed(work / f"{tag}_errbits.npz", err=np.packbits(err))
    write_once(out, rec)
    return rec
