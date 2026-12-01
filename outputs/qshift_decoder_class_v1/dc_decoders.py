"""Belief-matching candidates (B1, B2). Runs in the existing belief-matching environment (BeliefMatching 0.2.0)."""
from __future__ import annotations

import numpy as np

import dc_contract as K
from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m


def build(cond: str, name: str, prior: float):
    """-> decode(det) -> predictions, for a menu candidate at a static prior on the decomposed DEM."""
    from beliefmatching import BeliefMatching
    if prior not in K.PRIORS:
        raise ValueError("prior not in the pre-registered grid")
    cfg = K.CANDIDATES[name]
    spec, qubits = K.T.spec(cond)
    dem = m.build_decomposed_dem(m.build_candidate_circuit(spec, prior, qubits))
    bm = BeliefMatching.from_detector_error_model(dem, max_bp_iters=cfg["max_bp_iters"], bp_method=cfg["bp_method"])
    return lambda det: np.asarray(bm.decode_batch(np.asarray(det, dtype=np.uint8))).reshape(len(det), -1)[:, 0].astype(np.uint8)


def vote(*errs: np.ndarray) -> np.ndarray:
    """Majority of three error-bit arrays."""
    if len(errs) != 3:
        raise ValueError("a vote needs three members")
    return (np.sum(np.stack(errs).astype(np.int64), axis=0) >= 2)
