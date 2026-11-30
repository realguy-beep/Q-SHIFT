"""Write FB2_SEEDS.json, screened against every prior inventory through DB8's chain (CF2_SEEDS.json), DB8_SEEDS.json and
FB1_SEEDS.json.

As DB8: the screening chain imports a module named `contract` that differs from the learner catalogue's, so screening
and derivation run in a spawned child that never imports fb2_config. ADAPT2/3 seeds are at least 2^32; these are
below 2^31 (tested), so they cannot coincide.
"""
from __future__ import annotations

import hashlib
import json
import sys
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parent
V9 = ROOT.parent / "qshift_decoder_bank_v9"
NS = "qshift-fb2:dev"


def screened():
    """-> (values, record, derive). Child-process only."""
    sys.path.insert(0, str(V9))
    import prepare_db8 as P8
    vals, rec, derive = P8.screened()
    raw = (V9 / "DB8_SEEDS.json").read_bytes()
    v = set(json.loads(raw)["seeds"].values())
    vals |= v
    rec["outputs/qshift_decoder_bank_v9/DB8_SEEDS.json"] = {"sha256": hashlib.sha256(raw).hexdigest(), "values": len(v)}
    raw = (ROOT.parent / "qshift_fb1" / "FB1_SEEDS.json").read_bytes()
    v = set(json.loads(raw)["seeds"].values())
    vals |= v
    rec["outputs/qshift_fb1/FB1_SEEDS.json"] = {"sha256": hashlib.sha256(raw).hexdigest(), "values": len(v)}
    return vals, rec, derive


def screened_values():
    return screened()[0]


def _derive_all(keys):
    vals, rec, derive = screened()
    used, out = set(vals), {}
    for k in keys:
        out[k] = derive(NS, k, used)
        used.add(out[k])
    return out, rec, len(vals)


def main():
    so = ROOT / "FB2_SEEDS.json"
    if so.exists():
        raise SystemExit("FB2_SEEDS.json exists")
    import fb2_config as C
    keys = C.all_keys()
    with get_context("spawn").Pool(1) as pool:
        out, rec, n = pool.apply(_derive_all, (keys,))
    import studykit as SK
    SK.write_once_json(so, {"schema": "qshift-fb2-seeds-v1", "namespace": NS, "seeds": out, "screened": rec, "union_screened": n})
    print(len(out), "seeds; screened", n)


if __name__ == "__main__":
    main()
