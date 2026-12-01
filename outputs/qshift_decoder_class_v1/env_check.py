"""Environment equality check (DEV_PROTOCOL.md): in this interpreter, re-decode every target-80 rehearsal shot with
tuned PyMatching, L2s and K4 (at its frozen priors) and require error bits identical to target-80's rehearsal, which
ran in the default environment. Rehearsal shots are not data. Writes ENV_CHECK.json once.
"""
from __future__ import annotations

import importlib.metadata as md
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import dc_contract as K  # noqa: E402
import dc_jobs as J  # noqa: E402
import dev_jobs as TJ  # noqa: E402
import decoders as TD  # noqa: E402


def check(mode: str = "rehearse", src: Path | None = None) -> dict:
    swork, _ = TJ.dirs(mode, src)
    rows = []
    for c in K.CONDITIONS:
        fns = {"tuned": TD.matching_arms(c)["tuned"],
               "L2s": TD.build(c, "L2s", K.CONDITIONS[c]["l2s_prior"]),
               "K4": TD.build(c, "K4", K.k4_prior(c))}
        for qi in range(len(K.QS)):
            det, y, s = J.source_shots(mode, c, qi, src)
            n = len(y)
            for arm, fn in fns.items():
                err = fn(det) != y
                if arm == "tuned":
                    ref = J.bits(swork / f"{c}_q{qi}_match_errbits.npz", "tuned", n)
                else:
                    pr = K.CONDITIONS[c]["l2s_prior"] if arm == "L2s" else K.k4_prior(c)
                    ref = J.bits(swork / f"{c}_q{qi}_{arm}_{pr:.4f}_errbits.npz", "err", n)
                rows.append({"cond": c, "qi": qi, "arm": arm, "shots": n, "equal": bool(np.array_equal(err, ref))})
    return {"schema": "qshift-dc-env-check-v1", "mode": mode, "python": sys.version.split()[0],
            "versions": {p: md.version(p) for p in ("stim", "pymatching", "ldpc", "numpy", "scipy", "beliefmatching")},
            "all_equal": all(r["equal"] for r in rows), "rows": rows}


if __name__ == "__main__":
    res = check()
    J.write_once(ROOT / "ENV_CHECK.json", res)
    print("all_equal", res["all_equal"], res["versions"])
