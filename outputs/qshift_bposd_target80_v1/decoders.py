"""Decoders for the 80% target study: the frozen L2s control, the K1-K5 candidates and the matching arms.

The control uses the published LdpcBPOSD class unchanged. Candidates use the same hypergraph DEM matrix
(`dem_to_matrix(merge=True)`) and the same prediction rule (parity L.e-hat plus offsets).
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
from ldpc import BpLsdDecoder, BpOsdDecoder

import t80_contract as K
from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
from outputs.qshift_scalable_decoder_dev_v3.bposd import dem_to_matrix
from outputs.qshift_scalable_decoder_dev_v3_2.ldpc_bposd import LdpcBPOSD, gf2_rank


def hyper_dem(spec, q, qubits):
    return m.build_candidate_circuit(spec, q, qubits).detector_error_model(
        decompose_errors=False, approximate_disjoint_errors=True)


class Candidate:
    def __init__(self, dem, cfg: dict):
        self.dm = dem_to_matrix(dem, merge=True)
        cfg = dict(cfg)
        kind = cfg.pop("decoder")
        order = "osd_order" if kind == "bposd" else "lsd_order"
        # Same clamp as the published wrapper: ldpc 2.4.1 crashes when the order exceeds n - rank (toy DEMs only).
        free = self.dm.H.shape[1] - gf2_rank(self.dm.H)
        cfg[order] = min(int(cfg[order]), max(free, 0))
        self.order_used = cfg[order]
        cls = BpOsdDecoder if kind == "bposd" else BpLsdDecoder
        self.decoder = cls(sp.csr_matrix(self.dm.H), error_channel=list(map(float, self.dm.p)), **cfg)
        self.L = self.dm.L.astype(np.int64)

    def decode_batch(self, x: np.ndarray) -> np.ndarray:
        out = np.empty(len(x), dtype=np.uint8)
        for i, row in enumerate(np.asarray(x, dtype=np.uint8)):
            e = np.asarray(self.decoder.decode(row ^ self.dm.offset_detectors), dtype=np.int64)
            out[i] = (int(e @ self.L) % 2) ^ self.dm.offset_logical
        return out


def build(cond: str, name: str, prior: float):
    """-> decode(det) -> predictions, for 'L2s' or a candidate id at the given static prior."""
    spec, qubits = K.spec(cond)
    dem = hyper_dem(spec, prior, qubits)
    if name == "L2s":
        if prior != K.CONDITIONS[cond]["l2s_prior"]:
            raise ValueError("the L2s control runs only at its frozen prior")
        d = LdpcBPOSD(dem, K.L2S)
        return lambda det: np.asarray(d.decode_batch(det)[:, 0], dtype=np.uint8)
    if prior not in K.PRIORS:
        raise ValueError("prior not in the pre-registered grid")
    d = Candidate(dem, K.CANDIDATES[name])
    return d.decode_batch


def matching_arms(cond: str):
    """-> {arm: decode(det)} for the frozen tuned comparator and standard PyMatching (as in the showcase)."""
    spec, qubits = K.spec(cond)
    tuned = m.build_matching(m.build_decomposed_dem(
        m.build_candidate_circuit(spec, K.CONDITIONS[cond]["tuned_q_dec"], qubits)))
    nominal = m.build_matching(m.build_decomposed_dem(m.build_candidate_circuit(spec, 0.0, qubits)))
    return {"tuned": lambda d: np.asarray(tuned.decode_batch(d, enable_correlations=True)).reshape(-1).astype(np.uint8),
            "A_nominal": lambda d: np.asarray(nominal.decode_batch(d, enable_correlations=False)).reshape(-1).astype(np.uint8)}


def fake_sample(cond: str, q: float, n: int, seed: int):
    """Pipeline-test sampler: independent Bernoulli faults on merged DEM columns. No stim sampler call."""
    spec, qubits = K.spec(cond)
    dm = dem_to_matrix(hyper_dem(spec, q, qubits), merge=True)
    rng = np.random.default_rng(seed)
    e = (rng.random((n, dm.H.shape[1])) < dm.p).astype(np.int64)
    det = ((e @ dm.H.T.astype(np.int64)) % 2 ^ dm.offset_detectors).astype(np.uint8)
    y = ((e @ dm.L.astype(np.int64)) % 2 ^ dm.offset_logical).astype(np.uint8)
    return det, y
