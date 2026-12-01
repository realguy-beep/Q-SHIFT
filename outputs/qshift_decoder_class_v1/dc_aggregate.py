"""Apply the DEV_PROTOCOL.md selection rules to the Step D' records. Writes the selection once.

Usage:
  dc_aggregate.py dev        -> DEV_SELECTION.json (needs REHEARSAL_COST.json)
  dc_aggregate.py rehearse   -> REHEARSAL_COST.json and work/rehearse/SELECTION.json (not data)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import dc_contract as K  # noqa: E402
import dc_jobs as J  # noqa: E402
import dev_jobs as TJ  # noqa: E402
from dc_decoders import vote  # noqa: E402

LABELS = {"dev": "DEVELOPMENT ONLY: in-sample selection on target-80 Step D shots; never reused for evaluation",
          "rehearse": "REHEARSAL: not data", "fake": "FAKE SAMPLER: pipeline test, not data"}


def _t80_bits(mode, src, stem, name, pr, n):
    swork, srec = TJ.dirs(mode, src)
    r = json.loads((srec / f"{stem}_{name}_{pr:.4f}.json").read_text(encoding="utf-8"))
    b = J.bits(swork / f"{stem}_{name}_{pr:.4f}_errbits.npz", "err", n)
    if int(b.sum()) != r["errors"]:
        raise RuntimeError(f"target-80 error-bit mismatch {stem} {name}")
    return b


def load(mode: str, base: Path | None = None, src: Path | None = None) -> dict:
    """-> {cond: {"tuned": [..], "L2s": [..], "K4": [..], (name, prior): ([errors], [ms]), "bits": {...}}}."""
    work, rec_dir = J.dirs(mode, base)
    out = {}
    for c in K.CONDITIONS:
        t = {"tuned": [], "L2s": [], "K4": [], "tuned_ms": [], "bits": {}}
        for qi in range(len(K.QS)):
            stem = f"{c}_q{qi}"
            _, _, s = J.source_shots(mode, c, qi, src)
            n = s["shots"]
            tr = json.loads((rec_dir / f"{stem}_tuned.json").read_text(encoding="utf-8"))
            if not tr.get("equals_target80") or tr["errors"] != s["errors"]["tuned"]:
                raise RuntimeError(f"tuned environment check missing or failed {stem}")
            t["tuned"].append(s["errors"]["tuned"])
            t["tuned_ms"].append(tr["ms_per_shot"])
            tb = J.bits(TJ.dirs(mode, src)[0] / f"{stem}_match_errbits.npz", "tuned", n)
            t["L2s"].append(int(_t80_bits(mode, src, stem, "L2s", K.CONDITIONS[c]["l2s_prior"], n).sum()))
            kb = _t80_bits(mode, src, stem, "K4", K.k4_prior(c), n)
            t["K4"].append(int(kb.sum()))
            t["bits"][(qi, "tuned")] = tb
            t["bits"][(qi, "K4")] = kb
            for name in K.CANDIDATES:
                for pr in K.PRIORS:
                    r = json.loads((rec_dir / f"{stem}_{name}_{pr:.4f}.json").read_text(encoding="utf-8"))
                    if r["source_shots_sha256"] != s["shots_sha256"]:
                        raise RuntimeError(f"{stem} {name} decoded different shots")
                    b = J.bits(work / f"{stem}_{name}_{pr:.4f}_errbits.npz", "err", n)
                    if int(b.sum()) != r["errors"]:
                        raise RuntimeError(f"error-bit mismatch {stem} {name} {pr}")
                    e, ms = t.setdefault((name, pr), ([], []))
                    e.append(r["errors"])
                    ms.append(r["ms_per_shot"])
                    t["bits"][(qi, name, pr)] = b
        out[c] = t
    return out


def reduction(nz: int, nz_tuned: int) -> float:
    return 1.0 - nz / nz_tuned if nz_tuned > 0 else 0.0


def select_prior(t: dict, name: str):
    """Target-80 Step 0 rule: eligible if q=0 errors <= 1.10 x tuned q=0; fewest nonzero errors; ties -> smaller prior."""
    tab = {pr: t[(name, pr)][0] for pr in K.PRIORS}
    eligible = [pr for pr in K.PRIORS if tab[pr][0] <= K.GUARD_FACTOR * t["tuned"][0]]
    if eligible:
        return min(eligible, key=lambda pr: (tab[pr][1] + tab[pr][2], pr)), False, eligible
    return min(K.PRIORS, key=lambda pr: (tab[pr][0], pr)), True, eligible


def costs(data: dict) -> dict:
    """Mean ms per shot: B1/B2 over conditions, q and priors; tuned; V1 = B1 + K4 (target-80 rehearsal) + tuned."""
    out = {}
    for name in K.CANDIDATES:
        out[name] = float(np.mean([ms for t in data.values() for key, v in t.items()
                                   if isinstance(key, tuple) and key[0] == name for ms in v[1]]))
    out["tuned"] = float(np.mean([ms for t in data.values() for ms in t["tuned_ms"]]))
    out["V1"] = out["B1"] + K.t80_cost()["K4"] + out["tuned"]
    return out


def select(data: dict, cost: dict) -> dict:
    conds, control, cands = {}, {}, {}
    for c, t in data.items():
        nz_t = t["tuned"][1] + t["tuned"][2]
        control[c] = reduction(t["L2s"][1] + t["L2s"][2], nz_t)
        conds[c] = {"tuned_errors_by_q": t["tuned"], "L2s_errors_by_q": t["L2s"], "L2s_reduction": control[c],
                    "K4_prior": K.k4_prior(c), "K4_errors_by_q": t["K4"], "candidates": {}}
    red = {k: {} for k in (*K.CANDIDATES, *K.VOTE)}
    failed = {k: [] for k in red}
    for c, t in data.items():
        nz_t = t["tuned"][1] + t["tuned"][2]
        for name in K.CANDIDATES:
            pr, guard_failed, eligible = select_prior(t, name)
            e = t[(name, pr)][0]
            red[name][c] = reduction(e[1] + e[2], nz_t)
            if guard_failed:
                failed[name].append(c)
            conds[c]["candidates"][name] = {"prior": pr, "guard_failed": guard_failed, "eligible_priors": eligible,
                                            "errors_by_q": e, "reduction": red[name][c],
                                            "grid": {f"{p:.4f}": t[(name, p)][0] for p in K.PRIORS}}
        b1 = conds[c]["candidates"]["B1"]["prior"]
        e = [int(vote(t["bits"][(qi, "tuned")], t["bits"][(qi, "K4")], t["bits"][(qi, "B1", b1)]).sum())
             for qi in range(len(K.QS))]
        guard_failed = e[0] > K.GUARD_FACTOR * t["tuned"][0]
        red["V1"][c] = reduction(e[1] + e[2], nz_t)
        if guard_failed:
            failed["V1"].append(c)
        conds[c]["candidates"]["V1"] = {"members": {"tuned": K.CONDITIONS[c]["tuned_q_dec"], "K4": K.k4_prior(c),
                                                    "B1": b1},
                                        "guard_failed": guard_failed, "errors_by_q": e, "reduction": red["V1"][c]}
    for name in red:
        overall = float(np.mean(list(red[name].values())))
        cands[name] = {"overall_reduction": overall, "guard_failed_in": failed[name], "ms_per_shot": cost[name],
                       "eligible": not failed[name] and cost[name] <= K.COST_CAP_MS}
    control_overall = float(np.mean(list(control.values())))
    eligible = [k for k in cands if cands[k]["eligible"]]
    if not eligible:
        sel, decision = None, "STOP: NO ELIGIBLE CANDIDATE"
    else:
        sel = max(eligible, key=lambda k: (cands[k]["overall_reduction"], -cands[k]["ms_per_shot"]))
        gain = cands[sel]["overall_reduction"] - control_overall
        decision = ("PROCEED TO FREEZE (evaluation still needs owner approval)" if gain >= K.STOP_MARGIN
                    else "STOP: NO MEANINGFUL IMPROVEMENT")
    return {"conditions": conds, "candidates": cands, "L2s_overall_reduction": control_overall,
            "selected": sel, "decision": decision}


def aggregate(mode: str, base: Path | None = None, src: Path | None = None, cost: dict | None = None) -> dict:
    data = load(mode, base, src)
    measured = costs(data)
    if cost is None:
        cost = (json.loads((ROOT / "REHEARSAL_COST.json").read_text(encoding="utf-8"))["ms_per_shot"]
                if mode == "dev" else measured)
    res = select(data, cost)
    if mode == "dev":
        ref = K.t80_selection()["L2s_overall_reduction"]
        if abs(res["L2s_overall_reduction"] - ref) > 1e-12:
            raise RuntimeError("L2s control differs from target-80 DEV_SELECTION.json")
    res.update({"schema": "qshift-dc-dev-selection-v1", "mode": mode, "label": LABELS[mode],
                "cost_source": "REHEARSAL_COST.json" if mode == "dev" else "this run", "measured_ms_per_shot": measured,
                "python": sys.version.split()[0]})
    return res


def main() -> None:
    mode = sys.argv[1]
    if mode == "dev":
        res = aggregate("dev")
        J.write_once(ROOT / "DEV_SELECTION.json", res)
    elif mode == "rehearse":
        res = aggregate("rehearse")
        J.write_once(ROOT / "work" / "rehearse" / "SELECTION.json", res)
        J.write_once(ROOT / "REHEARSAL_COST.json", {"schema": "qshift-dc-rehearsal-cost-v1", "label": LABELS["rehearse"],
                                                     "shots_per_q": 300, "ms_per_shot": res["measured_ms_per_shot"]})
    else:
        raise SystemExit("usage: dc_aggregate.py dev|rehearse")
    for k, v in res["candidates"].items():
        print(k, f"overall {100 * v['overall_reduction']:.1f}%", f"{v['ms_per_shot']:.1f} ms", "guard_failed",
              v["guard_failed_in"])
    print("L2s", f"overall {100 * res['L2s_overall_reduction']:.1f}%", "| selected", res["selected"], "|", res["decision"])


if __name__ == "__main__":
    main()
