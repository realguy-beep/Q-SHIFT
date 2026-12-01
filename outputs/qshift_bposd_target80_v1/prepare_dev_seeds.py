"""Write DEV_SEEDS.json (Step D development seeds and rehearsal seeds), once.

Screening: the full FB2 chain (every standard seed inventory through FB2), plus FB2_SEEDS.json, plus every integer in
the other tracked seed-related JSON files whose formats differ (a conservative token scan). Files whose path names a
seal, hidden commitment or commit are never opened. As in FB2, the chain runs in a spawned child process because it
imports other studies' `contract` modules.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
OUT = ROOT / "DEV_SEEDS.json"
NS = "qshift-t80:dev:2026-11-30"
REHEARSAL_NS = "qshift-t80:dev-REHEARSAL:2026-11-30"
EXCLUDE = ("seal", "hidden", "commit")
INT = re.compile(rb"(?<![\w.])\d{1,19}(?![\w.])")


def other_seed_files():
    files = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    out = []
    for f in files:
        low = f.lower()
        if "seed" not in low or not low.endswith(".json") or any(x in low for x in EXCLUDE):
            continue
        if f.startswith("outputs/qshift_bposd_target80_v1/"):
            continue
        js = json.loads((REPO / f).read_bytes())
        if not (isinstance(js, dict) and isinstance(js.get("seeds"), dict)):
            out.append(f)
    return sorted(out)


def screened():
    """-> (values, record, derive). Child-process only."""
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(REPO / "outputs" / "qshift_fb2"))
    import prepare_fb2 as P
    vals, rec, derive = P.screened()
    raw = (REPO / "outputs" / "qshift_fb2" / "FB2_SEEDS.json").read_bytes()
    v = set(json.loads(raw)["seeds"].values())
    vals |= v
    rec["outputs/qshift_fb2/FB2_SEEDS.json"] = {"sha256": hashlib.sha256(raw).hexdigest(), "values": len(v)}
    for f in other_seed_files():
        raw = (REPO / f).read_bytes()
        v = {int(t) for t in INT.findall(raw)}
        vals |= v
        rec[f] = {"sha256": hashlib.sha256(raw).hexdigest(), "values": len(v), "method": "integer token scan"}
    return vals, rec, derive


def _derive_all(keys):
    vals, rec, derive = screened()
    used, seeds, reh = set(vals), {}, {}
    for k in keys:
        seeds[k] = derive(NS, k, used)
        used.add(seeds[k])
    for k in keys:
        reh[k] = derive(REHEARSAL_NS, k, used)
        used.add(reh[k])
    return seeds, reh, rec, len(vals)


def screened_values():
    """The screened set, computed in a fresh interpreter (safe to call from tests or worker processes)."""
    r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--screened"], capture_output=True, text=True,
                       check=True, cwd=REPO)
    return set(json.loads(r.stdout))


def main() -> None:
    if OUT.exists():
        raise SystemExit("DEV_SEEDS.json exists")
    sys.path.insert(0, str(ROOT))
    import t80_contract as K
    keys = [K.dev_key(c, qi) for c in K.CONDITIONS for qi in range(len(K.QS))]
    with get_context("spawn").Pool(1) as pool:
        seeds, reh, rec, n = pool.apply(_derive_all, (keys,))
    js = {"schema": "qshift-t80-dev-seeds-v1", "namespace": NS, "rehearsal_namespace": REHEARSAL_NS,
          "seeds": seeds, "rehearsal_seeds": reh, "screened": rec, "union_screened": n}
    with open(OUT, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(js, indent=2, sort_keys=True) + "\n")
    print(len(seeds), "dev seeds,", len(reh), "rehearsal; screened", n, "values from", len(rec), "files")


if __name__ == "__main__":
    if "--screened" in sys.argv:
        print(json.dumps(sorted(screened()[0])))
    else:
        main()
