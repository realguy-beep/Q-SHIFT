"""Frozen constants for the BP+OSD 80% target study (DESIGN_PLAN_DRAFT.md, DEV_PROTOCOL.md).

Named t80_contract (not contract) because the seed-screening chain imports other studies' `contract` modules.
"""
from __future__ import annotations

DISTANCE = 5
QS = (0.0, 0.01, 0.02)

# id: burst family, base p, frozen tuned comparator q_dec (correlated PyMatching), frozen L2s prior.
CONDITIONS = {
    "main": {"family": "scaled_v1", "p": 0.003, "tuned_q_dec": 0.0025, "l2s_prior": 0.01},
    "P2": {"family": "scaled_v1", "p": 0.002, "tuned_q_dec": 0.0025, "l2s_prior": 0.0025},
    "P4": {"family": "scaled_v1", "p": 0.004, "tuned_q_dec": 0.0025, "l2s_prior": 0.005},
    "F2": {"family": "centre_row", "p": 0.003, "tuned_q_dec": 0.0175, "l2s_prior": 0.01},
}

# Frozen published decoder (the control), exactly as in the robustness and Phase 2 studies.
L2S = {"bp_method": "product_sum", "schedule": "serial", "max_iter": 50, "osd_method": "OSD_CS", "osd_order": 10}

# The candidate menu, fixed before any data (DESIGN_PLAN_DRAFT.md). Not extended after data is seen.
CANDIDATES = {
    "K1": {"decoder": "bposd", "bp_method": "product_sum", "schedule": "serial", "max_iter": 50,
           "osd_method": "OSD_CS", "osd_order": 30},
    "K2": {"decoder": "bposd", "bp_method": "product_sum", "schedule": "serial", "max_iter": 200,
           "osd_method": "OSD_CS", "osd_order": 10},
    "K3": {"decoder": "bposd", "bp_method": "product_sum", "schedule": "serial", "max_iter": 200,
           "osd_method": "OSD_CS", "osd_order": 30},
    "K4": {"decoder": "bposd", "bp_method": "minimum_sum", "ms_scaling_factor": 0.625, "schedule": "serial",
           "max_iter": 200, "osd_method": "OSD_CS", "osd_order": 30},
}
# Removed before any data (DEV_PROTOCOL.md, amendment A1): ldpc 2.4.1's BpLsdDecoder corrupts the heap and kills the
# process (Windows 0xc0000374) at lsd_order 10 on fake-sampler shots of this DEM; order 8 survived the same 30 shots,
# so no order above 0 is reliably safe. A crash mid-run would break Step D.
EXCLUDED = {
    "K5": {"decoder": "bplsd", "bp_method": "product_sum", "schedule": "serial", "max_iter": 50,
           "lsd_method": "LSD_CS", "lsd_order": 10},
}
PRIORS = (0.0025, 0.005, 0.01, 0.02)

SHOTS = {"dev": 30_000, "rehearse": 300}
GUARD_FACTOR = 1.10        # candidate q=0 errors <= 1.10 x tuned q=0 errors
COST_CAP_MS = 25.0         # rehearsal ms per shot (mean over conditions, q and priors)
STOP_MARGIN = 0.05         # selected overall reduction must beat L2s by >= 5 percentage points
TARGET = 0.80


def spec(cond: str):
    from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
    c = CONDITIONS[cond]
    s = m.CodeSpec(distance=DISTANCE, gate_p=c["p"], measurement_p=c["p"])
    return s, m.burst_qubits(s, c["family"])


def dev_key(cond: str, qi: int) -> str:
    return f"t80:dev:{cond}:q{QS[qi]:.2f}"


def decode_jobs(skip=()):
    """Every (candidate, prior) decode per (condition, q): the L2s control at its frozen prior, then the menu.
    `skip`: candidates already ineligible by rehearsal cost (amendment A2); they are not decoded."""
    out = []
    for c in CONDITIONS:
        for qi in range(len(QS)):
            out.append((c, qi, "L2s", CONDITIONS[c]["l2s_prior"]))
            out.extend((c, qi, k, pr) for k in CANDIDATES if k not in skip for pr in PRIORS)
    return out


def over_cap(cost: dict) -> tuple:
    """Candidates whose rehearsal cost exceeds the cap: they cannot be selected, so Step D does not decode them."""
    return tuple(k for k in CANDIDATES if cost[k] > COST_CAP_MS)
