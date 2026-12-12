"""FB3 stage 3: FB3_SEEDS.json (the P3 runner's seed book) and FB3_PARAMS.json (each episode's parameters), from fresh
"qshift-fb3:dev" seeds screened against every prior inventory (FB2's chain: CF2's chain through DB8, DB8_SEEDS.json,
FB1_SEEDS.json, plus FB2_SEEDS.json and the target-80 study's DEV_SEEDS.json, every seed field of each). No sampling. Write once.

  python -B prepare_fb3.py

As FB2: the screening chain imports a module named `contract` that differs from the learner catalogue's, so screening
and derivation run in a spawned child that never imports fb3_config.

The book's "screened" lists the inventories the runner re-counts (reserved_seeds in the freeze): every screened file
whose seeds sit in the runner's SEED_FIELDS, with that count. Every screened file, whatever its layout, is in
"chain_screened" with the count the chain reported; all of them excluded the derived values.

It also writes FB3_IDENTITY.json (P1-11): every fixed key's circuit and DEM digests and decoder backend
(fb3_study.key_identity), with the installed versions of the packages they come from; the frozen preflight refuses a
key whose identity differs."""
from __future__ import annotations

import hashlib
import json
import sys
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
NS = "qshift-fb3:dev2"     # attempt 2: attempt 1 (qshift-fb3:dev) stopped at the memory limit before any draw
SEED_FIELDS = ("seeds", "rehearsal_seeds", "diag_seeds", "train_seeds", "screen_seeds")    # study_p2.SEED_FIELDS
EXTRA = ("qshift_decoder_bank_v9/DB8_SEEDS.json", "qshift_fb1/FB1_SEEDS.json", "qshift_fb2/FB2_SEEDS.json",
         "qshift_bposd_target80_v1/DEV_SEEDS.json",     # committed after FB2; the only later inventory that lists values
         "qshift_fb3/FB3_SEEDS.json", "qshift_fb3/FB3_PARAMS.json")     # FB3 attempt 1 (launched, no draw)
SEEDS_FILE, PARAMS_FILE = "FB3_SEEDS_A2.json", "FB3_PARAMS_A2.json"


def screened():
    """-> (values, record, derive). Child process only."""
    sys.path.insert(0, str(OUT / "qshift_decoder_bank_v9"))
    import prepare_db8 as P8
    vals, rec, derive = P8.screened()
    for rel in EXTRA:
        raw = (OUT / rel).read_bytes()
        doc = json.loads(raw)
        v = {x for f in SEED_FIELDS for x in (doc.get(f) or {}).values()}
        vals |= v
        rec[f"outputs/{rel}"] = {"sha256": hashlib.sha256(raw).hexdigest(), "values": len(v)}
    return vals, rec, derive


def _derive_all(keys):
    vals, rec, derive = screened()
    used, out = set(vals), {}
    for k in keys:
        out[k] = derive(NS, k, used)
        used.add(out[k])
    return out, rec, len(vals)


def runner_screened(rec):
    """The subset of the chain the runner re-counts: files whose SEED_FIELDS hold exactly the screened count."""
    out = {}
    for rel, r in sorted(rec.items()):
        p = OUT.parent / rel
        if not p.is_file() or "values" not in r:
            continue
        raw = p.read_bytes()
        doc = json.loads(raw)
        vals = {v for f in SEED_FIELDS for v in (doc.get(f) or {}).values()} if isinstance(doc, dict) else set()
        if vals and len(vals) == r["values"]:
            out[rel] = {"sha256": hashlib.sha256(raw).hexdigest(), "values": r["values"]}
    return out


def main():
    for name in (SEEDS_FILE, PARAMS_FILE):
        if (ROOT / name).exists():
            raise SystemExit(f"{name} exists")
    import fb3_config as C
    import fb3_study as S
    block = S.seed_keys(S.episodes())
    params = [f"fb3:params:{s}:e{e}" for s in C.SCHEDULES for e in range(C.EPISODES[s])]
    with get_context("spawn").Pool(1) as pool:
        out, rec, n = pool.apply(_derive_all, (block + params,))
    seeds = {k: out[k] for k in block}
    pseeds = {k: out[k] for k in params}
    if len(set(out.values())) != len(out):
        raise SystemExit("derived seeds repeat")
    import studykit as SK
    SK.write_once_json(ROOT / SEEDS_FILE, {"schema": "qshift-fb3-seeds-v1", "namespace": NS, "seeds": seeds,
                                                 "screened": runner_screened(rec), "chain_screened": rec,
                                                 "union_screened": n})
    prm = {f"{s}_e{e}": C.episode_params(s, e, int(pseeds[f"fb3:params:{s}:e{e}"]))
           for s in C.SCHEDULES for e in range(C.EPISODES[s])}
    SK.write_once_json(ROOT / PARAMS_FILE, {"schema": "qshift-fb3-params-v1", "namespace": NS,
                                                  "seeds": pseeds, "params": prm})  # under "seeds" so a later screen counts them
    from importlib.metadata import version
    ident = {"schema": "qshift-fb3-identity-v1",
             "versions": {d: version(d) for d in ("stim", "pymatching", "ldpc", "numpy")},
             "keys": {k: S.key_identity(k) for k in S.fixed_keys()}}
    if json.loads((ROOT / "FB3_IDENTITY.json").read_bytes()) != ident:      # attempt 1's, reused unchanged
        raise SystemExit("FB3_IDENTITY.json differs from the installed decoders")
    print(len(seeds), "block seeds,", len(pseeds), "parameter seeds; screened", n, "; identities", len(S.fixed_keys()))


if __name__ == "__main__":
    main()
