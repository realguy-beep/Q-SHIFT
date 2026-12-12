"""Decoder showcase: live demo runs of the frozen d=5 correlated-noise comparison, plus its published results.

What it shows: on a distance-5 rotated surface code (5 rounds) with synthetic weight-3 correlated X-bursts, the same
simulated shots are decoded three ways:

  standard   PyMatching with the nominal noise model (no burst terms, no correlations)
  tuned      the strongest static matcher of the frozen studies: correlated PyMatching at the selected q_dec
  bposd      hypergraph BP+OSD (ldpc, serial schedule, OSD_CS order 10) with the frozen static burst prior

Every setting is copied from a frozen, already-evaluated study (PRESETS[...]["source"]); nothing here is tuned.

DEMO ONLY. Live runs draw fresh random seeds, are labelled demo, and are never research evidence: they are not
pre-registered, are small, and are kept out of every study folder. They use no sealed or study seed files. The
published numbers (`published`) come from the frozen evaluations and are the results to quote.
"""
from __future__ import annotations

import math
import secrets
import sys
import threading
import time
import uuid
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

MAX_SHOTS = 20_000
DEFAULT_SHOTS = 10_000
QS = (0.0, 0.01, 0.02)
ARMS = ("standard", "tuned", "bposd")
ARM_LABELS = {"standard": "Standard PyMatching", "tuned": "Tuned correlated PyMatching",
              "bposd": "Correlation-aware BP+OSD"}
BPOSD = {"bp_method": "product_sum", "schedule": "serial", "max_iter": 50, "osd_method": "OSD_CS", "osd_order": 10}

# Frozen settings and published error counts (200,016 shots per q; arms standard/tuned/bposd = the studies'
# A_nominal/Astar/L2s). Sources: outputs/qshift_scalable_decoder_eval_d5_phase2_v1/results_v1/RESULTS.md and
# outputs/qshift_d5_robustness_v1/results_v1/RESULTS.md (checked against ANALYSIS.json by the tests).
PRESETS = {
    "main": {"label": "Main study: p = 0.003", "family": "scaled_v1", "p": 0.003,
             "tuned_q_dec": 0.0025, "bposd_prior": 0.01,
             "source": "outputs/qshift_scalable_decoder_eval_d5_phase2_v1",
             "published": {"shots_per_q": 200_016, "reduction_vs_tuned": 0.648, "ci": [0.612, 0.684],
                           "errors": {"standard": [239, 1006, 1774], "tuned": [247, 387, 386],
                                      "bposd": [134, 149, 123]}}},
    "P2": {"label": "Lower noise: p = 0.002", "family": "scaled_v1", "p": 0.002,
           "tuned_q_dec": 0.0025, "bposd_prior": 0.0025,
           "source": "outputs/qshift_d5_robustness_v1",
           "published": {"shots_per_q": 200_016, "reduction_vs_tuned": 0.781, "ci": [0.718, 0.838],
                         "errors": {"standard": [60, 564, 1031], "tuned": [95, 141, 179], "bposd": [30, 29, 41]}}},
    "P4": {"label": "Higher noise: p = 0.004", "family": "scaled_v1", "p": 0.004,
           "tuned_q_dec": 0.0025, "bposd_prior": 0.005,
           "source": "outputs/qshift_d5_robustness_v1",
           "published": {"shots_per_q": 200_016, "reduction_vs_tuned": 0.568, "ci": [0.530, 0.603],
                         "errors": {"standard": [549, 1572, 2448], "tuned": [568, 691, 750],
                                    "bposd": [298, 317, 306]}}},
    "F2": {"label": "Other burst shape: centre row", "family": "centre_row", "p": 0.003,
           "tuned_q_dec": 0.0175, "bposd_prior": 0.01,
           "source": "outputs/qshift_d5_robustness_v1",
           "published": {"shots_per_q": 200_016, "reduction_vs_tuned": 0.209, "ci": [0.133, 0.280],
                         "errors": {"standard": [244, 1336, 2265], "tuned": [202, 207, 233],
                                    "bposd": [144, 173, 175]}}},
}


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    """95% Wilson interval for a binomial rate."""
    if n == 0:
        return [0.0, 1.0]
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def published(preset: str) -> dict:
    """The frozen study's result for this preset, per q: errors, rates and intervals. No sampling."""
    P = PRESETS[preset]
    pub = P["published"]
    n = pub["shots_per_q"]
    rows = []
    for i, q in enumerate(QS):
        rows.append({"q": q, "shots": n, "arms": {a: {"errors": pub["errors"][a][i], "rate": pub["errors"][a][i] / n,
                                                       "ci": wilson(pub["errors"][a][i], n)} for a in ARMS}})
    return {"preset": preset, "label": P["label"], "source": P["source"], "kind": "published",
            "reduction_vs_tuned": pub["reduction_vs_tuned"], "reduction_ci": pub["ci"], "by_q": rows}


# ------------------------------------------------------------------ decoders, built once per (preset, q)
_CACHE: dict = {}
_CACHE_LOCK = threading.Lock()


def _models():
    from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
    from outputs.qshift_scalable_decoder_dev_v3_2.ldpc_bposd import LdpcBPOSD
    return m, LdpcBPOSD


def _spec(preset: str):
    m, _ = _models()
    P = PRESETS[preset]
    s = m.CodeSpec(distance=5, gate_p=P["p"], measurement_p=P["p"])
    return s, m.burst_qubits(s, P["family"])


def decoders(preset: str, q: float):
    """-> (circuit to sample, {arm: decode(det) -> predictions})."""
    key = (preset, q)
    with _CACHE_LOCK:
        if key in _CACHE:
            return _CACHE[key]
    m, LdpcBPOSD = _models()
    P = PRESETS[preset]
    spec, qubits = _spec(preset)
    circuit = m.build_candidate_circuit(spec, q, qubits)
    standard = m.build_matching(m.build_decomposed_dem(m.build_candidate_circuit(spec, 0.0, qubits)))
    tuned = m.build_matching(m.build_decomposed_dem(m.build_candidate_circuit(spec, P["tuned_q_dec"], qubits)))
    bp = LdpcBPOSD(m.build_candidate_circuit(spec, P["bposd_prior"], qubits).detector_error_model(
        decompose_errors=False, approximate_disjoint_errors=True), BPOSD)
    fns = {"standard": lambda d: np.asarray(standard.decode_batch(d, enable_correlations=False)).reshape(-1),
           "tuned": lambda d: np.asarray(tuned.decode_batch(d, enable_correlations=True)).reshape(-1),
           "bposd": lambda d: np.asarray(bp.decode_batch(d)[:, 0]).reshape(-1)}
    with _CACHE_LOCK:
        _CACHE[key] = (circuit, fns)
    return circuit, fns


# BP+OSD is ~13 ms per shot on one core, so its decoding is split across worker processes (same decoder, same
# settings, so the predictions are those of one process; only the wall time changes).
_POOL = None
_POOL_LOCK = threading.Lock()


def _bp_chunk(preset, q, det):
    return decoders(preset, q)[1]["bposd"](det)


def _bposd_parallel(preset, q, det):
    global _POOL
    import os
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool
    workers = max(1, min(8, (os.cpu_count() or 2) - 1))
    if workers == 1 or len(det) < 1000:
        return decoders(preset, q)[1]["bposd"](det)
    with _POOL_LOCK:
        if _POOL is None:
            _POOL = ProcessPoolExecutor(max_workers=workers)
    parts = np.array_split(det, workers)
    try:
        return np.concatenate(list(_POOL.map(_bp_chunk, [preset] * workers, [q] * workers, parts)))
    except BrokenProcessPool:
        # A crashed worker breaks the pool for good; drop it so the next run starts a fresh one, decode this run here.
        with _POOL_LOCK:
            _POOL = None
        return decoders(preset, q)[1]["bposd"](det)


def validate(preset, q, shots):
    if preset not in PRESETS:
        raise ValueError("unknown preset")
    if q not in QS:
        raise ValueError("burst strength must be one of 0, 0.01, 0.02")
    if type(shots) is not int or not 100 <= shots <= MAX_SHOTS:
        raise ValueError(f"shots must be a whole number from 100 to {MAX_SHOTS}")


def run_demo(preset: str, q: float, shots: int, seed: int | None = None, progress=None) -> dict:
    """One demo run: fresh shots, decoded by all three arms on the same shots. DEMO ONLY, not evidence."""
    validate(preset, q, shots)
    seed = secrets.randbits(63) if seed is None else int(seed)
    circuit, fns = decoders(preset, q)
    t0 = time.perf_counter()
    det, obs = circuit.compile_detector_sampler(seed=seed).sample(shots=shots, separate_observables=True)
    det, y = np.asarray(det, dtype=np.uint8), np.asarray(obs, dtype=np.uint8)[:, 0]
    sample_s = time.perf_counter() - t0
    arms, preds = {}, {}
    for i, a in enumerate(ARMS):
        if progress:
            progress(f"decoding with {ARM_LABELS[a]}", i / len(ARMS))
        t = time.perf_counter()
        preds[a] = (_bposd_parallel(preset, q, det) if a == "bposd" else fns[a](det)).astype(np.uint8)
        k = int((preds[a] != y).sum())
        arms[a] = {"errors": k, "rate": k / shots, "ci": wilson(k, shots),
                   "ms_per_shot": 1000 * (time.perf_counter() - t) / shots}
    only = {"bposd_only": int(((preds["bposd"] != y) & (preds["tuned"] == y)).sum()),
            "tuned_only": int(((preds["tuned"] != y) & (preds["bposd"] == y)).sum())}
    tk = arms["tuned"]["errors"]
    return {"kind": "demo", "label": "DEMO run: fresh random seed, not research evidence", "preset": preset,
            "preset_label": PRESETS[preset]["label"], "q": q, "shots": shots, "seed": seed,
            "sampling_seconds": sample_s, "arms": arms, "discordant": only,
            "reduction_vs_tuned": None if tk == 0 else 1 - arms["bposd"]["errors"] / tk}


# ------------------------------------------------------------------ one demo at a time, in the background
class DemoRunner:
    def __init__(self):
        self._lock = threading.Lock()
        self.job = None
        self.history = []                 # finished demo runs of this server session, newest last

    def start(self, preset: str, q: float, shots: int) -> dict:
        validate(preset, q, shots)
        with self._lock:
            if self.job and self.job["state"] == "running":
                raise RuntimeError("a demo run is already running")
            job = {"id": uuid.uuid4().hex, "state": "running", "preset": preset, "q": q, "shots": shots,
                   "stage": "starting", "fraction": 0.0, "result": None, "error": None}
            self.job = job
        threading.Thread(target=self._work, args=(job,), daemon=True).start()
        return dict(job)

    def _work(self, job):
        def progress(stage, frac):
            job["stage"], job["fraction"] = stage, frac
        try:
            progress("building decoders and sampling", 0.0)
            job["result"] = run_demo(job["preset"], job["q"], job["shots"], progress=progress)
            job["state"], job["fraction"], job["stage"] = "done", 1.0, "done"
            with self._lock:
                self.history.append(job["result"])
                del self.history[:-50]
        except Exception as ex:          # noqa: BLE001  reported to the page
            job["state"], job["error"] = "failed", f"{type(ex).__name__}: {ex}"

    def snapshot(self) -> dict:
        with self._lock:
            tally = {}
            for r in self.history:
                t = tally.setdefault((r["preset"], r["q"]), {"preset": r["preset"], "q": r["q"], "runs": 0, "shots": 0,
                                                             "errors": {a: 0 for a in ARMS}})
                t["runs"] += 1
                t["shots"] += r["shots"]
                for a in ARMS:
                    t["errors"][a] += r["arms"][a]["errors"]
            return {"job": dict(self.job) if self.job else None, "tally": list(tally.values())}
