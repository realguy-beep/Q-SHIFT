"""Apply the DEV_PROTOCOL.md selection rules to the Step D (or rehearsal / fake) records. Writes the selection once.

Usage:
  dev_aggregate.py dev                 -> DEV_SELECTION.json (needs REHEARSAL_COST.json)
  dev_aggregate.py rehearse            -> REHEARSAL_COST.json and work/rehearse/SELECTION.json (not data)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import t80_contract as K  # noqa: E402
import dev_jobs as J  # noqa: E402

LABELS = {"dev": "DEVELOPMENT ONLY: in-sample selection on Step D shots; never reused for evaluation",
          "rehearse": "REHEARSAL: not data", "fake": "FAKE SAMPLER: pipeline test, not data"}


def bits(path: Path, key: str, n: int) -> np.ndarray:
    with np.load(path) as z:
        return np.unpackbits(z[key])[:n].astype(bool)


def load(mode: str, base: Path | None = None, skip=()):
    """-> {cond: {"tuned": [q0,q1,q2], "A_nominal": [...], (name, prior): ([errors], [ms])}} with integrity checks."""
    work, rec_dir = J.dirs(mode, base)
    out = {}
    for c in K.CONDITIONS:
        t = {"tuned": [], "A_nominal": []}
        for qi in range(len(K.QS)):
            s = json.loads((rec_dir / f"{c}_q{qi}_sample.json").read_text(encoding="utf-8"))
            if s["seed"] != J.seed_for(mode, c, qi):
                raise RuntimeError(f"seed mismatch {c} q{qi}")
            for arm in ("tuned", "A_nominal"):
                b = bits(work / f"{c}_q{qi}_match_errbits.npz", arm, s["shots"])
                if int(b.sum()) != s["errors"][arm]:
                    raise RuntimeError(f"error-bit mismatch {c} q{qi} {arm}")
                t[arm].append(int(b.sum()))
        for (c2, qi, name, pr) in K.decode_jobs(skip):
            if c2 != c:
                continue
            r = json.loads((rec_dir / f"{c}_q{qi}_{name}_{pr:.4f}.json").read_text(encoding="utf-8"))
            b = bits(work / f"{c}_q{qi}_{name}_{pr:.4f}_errbits.npz", "err", r["shots"])
            if int(b.sum()) != r["errors"]:
                raise RuntimeError(f"error-bit mismatch {c} q{qi} {name} {pr}")
            e, ms = t.setdefault((name, pr), ([], []))
            e.append(r["errors"])
            ms.append(r["ms_per_shot"])
        out[c] = t
    return out


def reduction(nz: int, nz_tuned: int) -> float:
    return 1.0 - nz / nz_tuned if nz_tuned > 0 else 0.0


def select_prior(t: dict, name: str):
    """Step 0 rule: eligible if q=0 errors <= 1.10 x tuned q=0; fewest nonzero errors; ties -> smaller prior."""
    tab = {pr: t[(name, pr)][0] for pr in K.PRIORS}
    eligible = [pr for pr in K.PRIORS if tab[pr][0] <= K.GUARD_FACTOR * t["tuned"][0]]
    if eligible:
        return min(eligible, key=lambda pr: (tab[pr][1] + tab[pr][2], pr)), False, eligible
    return min(K.PRIORS, key=lambda pr: (tab[pr][0], pr)), True, eligible


def costs(data: dict) -> dict:
    """Mean ms per shot per candidate (and L2s) over conditions, q and priors."""
    out = {}
    names = {key[0] for c in data for key in data[c] if isinstance(key, tuple)}
    for name in [n for n in ("L2s", *K.CANDIDATES) if n in names]:
        v = [ms for c in data for key, val in data[c].items() if isinstance(key, tuple) and key[0] == name
             for ms in val[1]]
        out[name] = float(np.mean(v))
    return out


def select(data: dict, cost: dict) -> dict:
    conds = {}
    control = {}
    for c, t in data.items():
        nz_t = t["tuned"][1] + t["tuned"][2]
        e = t[("L2s", K.CONDITIONS[c]["l2s_prior"])][0]
        control[c] = reduction(e[1] + e[2], nz_t)
        conds[c] = {"tuned_errors_by_q": t["tuned"], "A_nominal_errors_by_q": t["A_nominal"],
                    "L2s_errors_by_q": e, "L2s_reduction": control[c], "candidates": {}}
    cands = {}
    run = {key[0] for c in data for key in data[c] if isinstance(key, tuple)}
    for name in K.CANDIDATES:
        if name not in run:
            cands[name] = {"run": False, "ms_per_shot": cost[name], "eligible": False,
                           "reason": "rehearsal cost above the cap; not decoded (amendment A2)"}
            continue
        red, failed = {}, []
        for c, t in data.items():
            pr, guard_failed, eligible = select_prior(t, name)
            e = t[(name, pr)][0]
            red[c] = reduction(e[1] + e[2], t["tuned"][1] + t["tuned"][2])
            if guard_failed:
                failed.append(c)
            conds[c]["candidates"][name] = {"prior": pr, "guard_failed": guard_failed, "eligible_priors": eligible,
                                            "errors_by_q": e, "reduction": red[c],
                                            "grid": {f"{p:.4f}": t[(name, p)][0] for p in K.PRIORS}}
        overall = float(np.mean(list(red.values())))
        cands[name] = {"run": True, "overall_reduction": overall, "guard_failed_in": failed, "ms_per_shot": cost[name],
                       "eligible": not failed and cost[name] <= K.COST_CAP_MS}
    control_overall = float(np.mean(list(control.values())))
    eligible = [k for k in K.CANDIDATES if cands[k]["eligible"]]
    if not eligible:
        sel, decision = None, "STOP: NO ELIGIBLE CANDIDATE"
    else:
        sel = max(eligible, key=lambda k: (cands[k]["overall_reduction"], -cands[k]["ms_per_shot"]))
        gain = cands[sel]["overall_reduction"] - control_overall
        decision = ("PROCEED TO FREEZE (evaluation still needs owner approval)" if gain >= K.STOP_MARGIN
                    else "STOP: NO MEANINGFUL IMPROVEMENT")
    return {"conditions": conds, "candidates": cands, "L2s_overall_reduction": control_overall,
            "selected": sel, "selected_priors": {c: conds[c]["candidates"][sel]["prior"] for c in conds} if sel else None,
            "decision": decision}


def aggregate(mode: str, base: Path | None = None, cost: dict | None = None) -> dict:
    skip = ()
    if cost is None and mode == "dev":
        cost = json.loads((ROOT / "REHEARSAL_COST.json").read_text(encoding="utf-8"))["ms_per_shot"]
        skip = K.over_cap(cost)
    data = load(mode, base, skip)
    measured = costs(data)
    if cost is None:
        cost = measured
    res = select(data, cost)
    res.update({"schema": "qshift-t80-dev-selection-v1", "mode": mode, "label": LABELS[mode],
                "cost_source": "REHEARSAL_COST.json" if mode == "dev" else "this run", "measured_ms_per_shot": measured})
    return res


def main() -> None:
    mode = sys.argv[1]
    if mode == "dev":
        res = aggregate("dev")
        J.write_once(ROOT / "DEV_SELECTION.json", res)
    elif mode == "rehearse":
        res = aggregate("rehearse")
        J.write_once(ROOT / "work" / "rehearse" / "SELECTION.json", res)
        J.write_once(ROOT / "REHEARSAL_COST.json", {"schema": "qshift-t80-rehearsal-cost-v1", "label": LABELS["rehearse"],
                                                     "shots_per_q": K.SHOTS["rehearse"],
                                                     "ms_per_shot": res["measured_ms_per_shot"]})
    else:
        raise SystemExit("usage: dev_aggregate.py dev|rehearse")
    for k, v in res["candidates"].items():
        if v["run"]:
            print(k, f"overall {100 * v['overall_reduction']:.1f}%", f"{v['ms_per_shot']:.1f} ms", "guard_failed", v["guard_failed_in"])
        else:
            print(k, "not decoded:", v["reason"])
    print("L2s", f"overall {100 * res['L2s_overall_reduction']:.1f}%", "| selected", res["selected"], "|", res["decision"])


if __name__ == "__main__":
    main()
