"""FB2-dev analysis (PROTOCOL_FB2.md section 4; FB1's criteria B1-B4, primary IDK3) and reported values.

  python fb2_analyze.py <out_dir>       # reads work/dev; writes ANALYSIS.json (run twice -> identical bytes)

Loading is v8 runkit.load_strict. Descriptive contrasts carry no p value.
"""
from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

import numpy as np

import fb2_config as C  # noqa: I001
import runkit as RK  # noqa: E402

ID_ARMS = tuple(C.ID_ARMS)
INBANK = tuple(C.INBANK)


def sign_test_p(d):
    """One-sided exact sign test that the arm has fewer errors: P(at least k wins of n non-tied)."""
    nz = [x for x in d if x != 0]
    n, k = len(nz), sum(x < 0 for x in nz)
    return 1.0 if n == 0 else float(sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n)


def seeds_for(seeds):
    def f(s, e):
        return {f"b{t:02d}:{p}": int(seeds[C.block_key(s, e, t, p)]) for t in range(C.BLOCKS) for p in C.PARTS
                if p != "eval" or t in C.SCORED}
    return f


def expected_key(state):
    """The key a right identification gives for rows of `state`; None where only "none" is right."""
    if state == "OFF":
        return "bank:OFF"
    if state in C.STATES:
        return "bank:" + state
    if state.startswith("IN"):
        c = C.SELECTION["panels"]["U_IN"][int(state[2:])]["class_index"]
        e = C.CLASSES[c]
        return "bank:" + e["bank"] if e["bank"] else f"class:{c}"
    if state in ("E", "UN"):
        return f"class:{C.SELECTION['named_class_index'][state]}"
    return None


def episode_rows(recs, run):
    rows = []
    for r in recs:
        z = np.load(Path(run) / r["archive"])
        arms = ("W0F", "ORACLE") + ID_ARMS
        per = {a: [b["errors"][a] for b in r["blocks"]] for a in arms}
        onset = r["params"].get("onset")

        def shot_harm(arm):
            return int(sum((np.unpackbits(z[f"b{b['block']:02d}_{arm}"])[:C.EVAL_PER_BLOCK] &
                            ~np.unpackbits(z[f"b{b['block']:02d}_W0F"])[:C.EVAL_PER_BLOCK]).sum() for b in r["blocks"]))
        ids = []
        for x in r["fb1"]["identifications"]:
            st = r["states"][x["alarm"] - 1]
            want = expected_key(st)
            ids.append({"L": x["L"], "alarm": x["alarm"], "state": st, "key": x["key"], "right": x["key"] == want,
                        "accepted": x["key"] is not None, "carry": x["carry"], "class": x["class"], "T": x["T"]})
        near = [i for i, b in enumerate(r["blocks"]) if onset is not None and onset <= b["block"] <= onset + 3]
        rows.append({"schedule": r["schedule"], "episode": r["episode"], "onset": onset,
                     "errors": {a: sum(per[a]) for a in arms}, "per_block": per,
                     "onset_blocks": {a: sum(per[a][i] for i in near) for a in arms},
                     "shot_harm": {a: shot_harm(a) for a in ID_ARMS},
                     "sources": {a: [b["fb1"]["source"][a] for b in r["blocks"]] for a in ID_ARMS},
                     "identifications": ids})
    return rows


def _d(row, arm):
    return row["errors"][arm] - row["errors"]["W0F"]


def _block_max(row, arm):
    return max(a - w for a, w in zip(row["per_block"][arm], row["per_block"]["W0F"]))


def criteria(rows, arm):
    sel = lambda ps: [r for r in rows if r["schedule"] in ps]  # noqa: E731
    out = {}
    u = sel(("U_IN",))
    gap = sum(r["errors"]["W0F"] - r["errors"]["ORACLE"] for r in u)
    gain = sum(r["errors"]["W0F"] - r["errors"][arm] for r in u)
    p = sign_test_p([_d(r, arm) for r in u])
    out["B1"] = {"gap": gap, "gain": gain, "share": gain / gap if gap > 0 else None, "sign_p": p,
                 "pass": gap > 0 and gain >= C.B1_GAP_SHARE * gap and p <= C.B1_ALPHA}
    b2 = {}
    for ps in C.B2_PANELS:
        x = sel((ps,))
        b2[ps] = {"pooled": sum(_d(r, arm) for r in x), "worst_episode": max(_d(r, arm) for r in x),
                  "worst_block": max(_block_max(r, arm) for r in x)}
        b2[ps]["pass"] = b2[ps]["pooled"] <= 0 and b2[ps]["worst_episode"] <= C.UNKNOWN_EPISODE_CAP and \
            b2[ps]["worst_block"] <= C.BLOCK_CAP
    out["B2"] = {**b2, "pass": all(v["pass"] for v in b2.values())}
    x = sel(("U_NEAR",))
    out["B3"] = {"pooled": sum(_d(r, arm) for r in x), "worst_episode": max(_d(r, arm) for r in x)}
    out["B3"]["pass"] = out["B3"]["pooled"] <= 0 and out["B3"]["worst_episode"] <= C.UNKNOWN_EPISODE_CAP
    x = sel(INBANK)
    nulls = {ps: sum(_d(r, arm) for r in sel((ps,))) for ps in C.NULL_PANELS}
    out["B4"] = {"pooled": sum(_d(r, arm) for r in x), "worst_episode": max(_d(r, arm) for r in x), "null_pooled": nulls}
    out["B4"]["pass"] = out["B4"]["pooled"] <= 0 and out["B4"]["worst_episode"] <= C.INBANK_EPISODE_CAP and \
        all(v <= 0 for v in nulls.values())
    out["ADVANCE"] = all(out[k]["pass"] for k in ("B1", "B2", "B3", "B4"))
    return out


def decide(by_arm):
    """Section 4: ID is primary; another ID arm may be proposed only if it passes all and ID fails only B1 or B4."""
    p = by_arm[C.PRIMARY]
    failed = [k for k in ("B1", "B2", "B3", "B4") if not p[k]["pass"]]
    alt = [a for a in ID_ARMS if a != C.PRIMARY and by_arm[a]["ADVANCE"]] if failed in (["B1"], ["B4"]) else []
    harm = bool({"B2", "B3"} & set(failed))
    return {"ADVANCE": p["ADVANCE"], "failed": failed, "line_stops": harm or failed == ["B1"],
            "harm_failure": harm, "alternatives_that_may_be_proposed": alt}


def reported(rows):
    out = {}
    for s in C.SCHEDULES:
        x = [r for r in rows if r["schedule"] == s]
        ids = [i for r in x for i in r["identifications"]]
        out[s] = {"episodes": len(x), "errors": {a: sum(r["errors"][a] for r in x) for a in ("W0F", "ORACLE") + ID_ARMS},
                  "onset_blocks": {a: sum(r["onset_blocks"][a] for r in x) for a in ("W0F", "ORACLE") + ID_ARMS},
                  "shot_harm": {a: sum(r["shot_harm"][a] for r in x) for a in ID_ARMS},
                  "describe": {a: RK.describe([_d(r, a) for r in x]) for a in ID_ARMS},
                  "identifications": {f"L{L}": {"n": sum(i["L"] == L for i in ids), "accepted": sum(i["accepted"] and i["L"] == L for i in ids),
                                                "right": sum(i["right"] and i["L"] == L for i in ids),
                                                "wrong_accepted": sum(i["accepted"] and not i["right"] and i["L"] == L for i in ids)}
                                      for L in (1, 2)},
                  "fallback_blocks": {a: sum(v == "fallback" for r in x for v in r["sources"][a]) for a in ID_ARMS},
                  "carry": dict(sorted({str(g): sum(i["carry"] == g for i in ids) for g in {i["carry"] for i in ids}}.items()))}
    both = {c["index"] for c in C.CLASSES if c["both_flips"]}
    u = [r for r in rows if r["schedule"] == "U_IN"]
    out["U_IN_both_flip_classes"] = [{"episode": r["episode"], "d_ID": _d(r, "ID")} for r in u
                                     if C.SELECTION["panels"]["U_IN"][r["episode"]]["class_index"] in both]
    return out


def analyze(out_dir, run=None):
    run = Path(run or C.ROOT / "work" / "dev")
    seeds = json.loads((C.ROOT / "FB2_SEEDS.json").read_text(encoding="utf-8"))["seeds"]
    st, recs = RK.load_strict(run, C.EPISODES, C.ARMS, C.EVAL_PER_BLOCK, C.SCORED, seeds_for(seeds))
    rows = episode_rows(sorted(recs, key=lambda r: (C.SCHEDULES.index(r["schedule"]), r["episode"])), run)
    by_arm = {a: criteria(rows, a) for a in ID_ARMS}
    doc = {"criteria": by_arm, "decision": decide(by_arm), "reported": reported(rows), "rows": rows,
           "run_status": {k: st[k] for k in ("state", "n_jobs") if k in st}}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=False)
    import studykit as SK
    SK.write_once_json(out / "ANALYSIS.json", doc)


if __name__ == "__main__":
    analyze(sys.argv[1])
