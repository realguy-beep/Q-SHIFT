"""Step D jobs (DEV_PROTOCOL.md). Modes: dev (real Step D), rehearse (rehearsal seeds, not data), fake (no stim).

sample(mode, cond, qi): draw the shots, save them, decode the tuned and nominal matching arms.
decode(mode, cond, qi, name, prior): decode the saved shots with L2s or a candidate at one static prior.
Every output is written once; reruns are refused.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
for p in (str(ROOT), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)
import t80_contract as K  # noqa: E402
import decoders as D  # noqa: E402

MODES = ("dev", "rehearse", "fake")


def dirs(mode: str, base: Path | None = None):
    """-> (work dir for arrays, record dir). Real dev records go to results/, everything else stays in work/."""
    if mode not in MODES:
        raise ValueError(mode)
    if base is None:
        base = ROOT / "work" / mode
        rec = ROOT / "results" / "dev_json" if mode == "dev" else base / "json"
    else:
        rec = base / "json"
    return base, rec


def seed_for(mode: str, cond: str, qi: int) -> int:
    if mode == "fake":
        return int.from_bytes(hashlib.sha256(f"t80:fake:{cond}:{qi}".encode()).digest()[:4], "big")
    seeds = json.loads((ROOT / "DEV_SEEDS.json").read_text(encoding="utf-8"))
    return int(seeds["seeds" if mode == "dev" else "rehearsal_seeds"][K.dev_key(cond, qi)])


def write_once(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def load_shots(work: Path, stem: str):
    with np.load(work / f"{stem}_shots.npz") as z:
        return np.unpackbits(z["detectors"], axis=1)[:, : int(z["num_detectors"])], z["observables"].copy()


def sample(mode: str, cond: str, qi: int, base: Path | None = None, shots: int | None = None) -> dict:
    work, rec_dir = dirs(mode, base)
    work.mkdir(parents=True, exist_ok=True)
    stem = f"{cond}_q{qi}"
    if (rec_dir / f"{stem}_sample.json").exists() or (work / f"{stem}_shots.npz").exists():
        raise SystemExit(f"{stem} already sampled; refusing to rerun")
    if mode == "dev" and not (ROOT / "DEV_AUTHORIZATION.json").exists():
        raise SystemExit("Step D sampling is not authorized (DEV_AUTHORIZATION.json missing)")
    seed = seed_for(mode, cond, qi)
    n = shots if mode == "fake" else K.SHOTS[mode]
    q = K.QS[qi]
    if mode == "fake":
        det, y = D.fake_sample(cond, q, n, seed)
    else:
        from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
        spec, qubits = K.spec(cond)
        d, o = m.build_candidate_circuit(spec, q, qubits).compile_detector_sampler(seed=seed).sample(
            shots=n, separate_observables=True)
        det, y = np.asarray(d, dtype=np.uint8), np.asarray(o, dtype=np.uint8)[:, 0]
    path = work / f"{stem}_shots.npz"
    np.savez_compressed(path, detectors=np.packbits(det, axis=1), observables=y, num_detectors=det.shape[1])
    errs, bits = {}, {}
    for arm, fn in D.matching_arms(cond).items():
        err = fn(det) != y
        errs[arm] = int(err.sum())
        bits[arm] = np.packbits(err)
    np.savez_compressed(work / f"{stem}_match_errbits.npz", **bits)
    rec = {"cond": cond, "qi": qi, "q": q, "mode": mode, "seed": seed, "shots": n, "errors": errs,
           "shots_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    write_once(rec_dir / f"{stem}_sample.json", rec)
    return rec


def decode(mode: str, cond: str, qi: int, name: str, prior: float, base: Path | None = None) -> dict:
    work, rec_dir = dirs(mode, base)
    stem = f"{cond}_q{qi}"
    out = rec_dir / f"{stem}_{name}_{prior:.4f}.json"
    if out.exists():
        raise SystemExit(f"{out.name} exists; refusing to rerun")
    srec = json.loads((rec_dir / f"{stem}_sample.json").read_text(encoding="utf-8"))
    if hashlib.sha256((work / f"{stem}_shots.npz").read_bytes()).hexdigest() != srec["shots_sha256"]:
        raise RuntimeError(f"{stem} shot archive changed since sampling")
    det, y = load_shots(work, stem)
    fn = D.build(cond, name, prior)
    t = time.perf_counter()
    err = fn(det) != y
    sec = time.perf_counter() - t
    np.savez_compressed(work / f"{stem}_{name}_{prior:.4f}_errbits.npz", err=np.packbits(err))
    rec = {"cond": cond, "qi": qi, "name": name, "prior": prior, "mode": mode, "shots": int(len(y)),
           "errors": int(err.sum()), "ms_per_shot": 1000 * sec / len(y)}
    write_once(out, rec)
    return rec
