"""Frozen constants for the decoder-class study (DESIGN_PLAN_DRAFT.md, DEV_PROTOCOL.md).

Conditions, q values, the prior grid and the guard are taken from the target-80 study unchanged. K4's priors and the
L2s development reduction come from target-80's committed DEV_SELECTION.json, pinned by SHA-256.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
T80 = REPO / "outputs" / "qshift_bposd_target80_v1"
for p in (str(T80), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)
import t80_contract as T  # noqa: E402

CONDITIONS = T.CONDITIONS
QS = T.QS
PRIORS = T.PRIORS
GUARD_FACTOR = T.GUARD_FACTOR  # 1.10

# The candidate menu, fixed before any data (DESIGN_PLAN_DRAFT.md). Not extended after data is seen.
CANDIDATES = {
    "B1": {"decoder": "beliefmatching", "bp_method": "product_sum", "max_bp_iters": 20},
    "B2": {"decoder": "beliefmatching", "bp_method": "product_sum", "max_bp_iters": 50},
}
# Majority vote of three decoders' predictions: tuned PyMatching, K4 at its frozen target-80 priors, B1 at B1's
# selected prior. Computed from saved error bits (all three share the true observable, so the majority of the error
# bits is the error of the majority prediction).
VOTE = {"V1": ("tuned", "K4", "B1")}

COST_CAP_MS = 60.0   # rehearsal ms per shot
STOP_MARGIN = 0.03   # selected overall reduction must beat L2s by >= 3 percentage points
TARGET = 0.65

T80_SELECTION_SHA256 = "01846e8f34e31d4027f192315d6866074d1393dbf85bde954d04562e952846b8"
T80_COST_SHA256 = "3598882d314eb266af4370daff664a70dcd27c065967d54ad4681948db3f9eeb"


def _pinned(name: str, sha: str) -> dict:
    raw = (T80 / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise RuntimeError(f"target-80 {name} changed")
    return json.loads(raw)


def t80_selection() -> dict:
    return _pinned("DEV_SELECTION.json", T80_SELECTION_SHA256)


def t80_cost() -> dict:
    return _pinned("REHEARSAL_COST.json", T80_COST_SHA256)["ms_per_shot"]


def k4_prior(cond: str) -> float:
    return t80_selection()["conditions"][cond]["candidates"]["K4"]["prior"]


def decode_jobs():
    """Every (condition, q, name, prior): a tuned re-decode (environment check, prior None), then the menu."""
    out = []
    for c in CONDITIONS:
        for qi in range(len(QS)):
            out.append((c, qi, "tuned", None))
            out.extend((c, qi, k, pr) for k in CANDIDATES for pr in PRIORS)
    return out
