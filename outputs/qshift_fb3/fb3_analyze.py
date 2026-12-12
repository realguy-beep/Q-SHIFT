"""FB3 analysis (plan section 1; FB2's criteria B1-B4 unchanged, primary IDK3), run by the frozen `admit` entry after
the runner's full replay and the independent scorer.

Differences from fb2_analyze.py, each from Codex's FB2 review:
  - F07: any failure of the primary stops the line (FB2's code left out a B4-only failure). Tested.
  - F05: the estimands are written into the output; an episode-level bootstrap interval for the B1 share is reported
    only and changes nothing.
  - F04: AD3, STATIC and A_nominal are reported against W0F on the same rows, by panel; they decide nothing.
  - F08: the OFF veto, action-time correctness of IDK3's key and pooled harm are reported separately.
Also: the per-shot harm count of FB2 (shot_harm) is not available from per-partition scores and is not reported.
"""
from __future__ import annotations

import json
from math import comb

import numpy as np

import fb3_config as C  # noqa: I001
import fb3_reconstruct as RC

ID_ARMS = tuple(C.ID_ARMS)
INBANK = tuple(C.INBANK)
COMPARATORS = ("AD3", "STATIC", "A_nominal")
BOOT_N, BOOT_SEED = 10_000, 20261202
ESTIMANDS = {
    "d": "arm errors minus W0F errors on the same evaluation rows, summed over blocks 6-29 of an episode",
    "B1": "U_IN only: the pooled gain (W0F - IDK3) as a share of the pooled gap (W0F - ORACLE), against 0.50; and the "
          "one-sided exact sign test over the 16 episodes' d (ties dropped), against 0.05. The sign test is "
          "directional; the share is a point estimate on this sample",
    "B2_B4": "observed caps on this sample (pooled d, worst episode d, worst block d, null-panel pooled d); "
             "no population bound on harm",
    "B1_share_interval": "reported only: 2.5% and 97.5% quantiles of the pooled share over 10,000 resamples of the 16 "
                         "U_IN episodes with replacement (seed 20261202); decides nothing",
}


def sign_test_p(d):
    """One-sided exact sign test that the arm has fewer errors: P(at least k wins of n non-tied)."""
    nz = [x for x in d if x != 0]
    n, k = len(nz), sum(x < 0 for x in nz)
    return 1.0 if n == 0 else float(sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n)


def expected_key(state):
    """fb2_analyze.expected_key, unchanged: the key a right identification gives for rows of `state`."""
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


def episode_rows(records, scores, params):
    arms = ("W0F", "ORACLE") + ID_ARMS + COMPARATORS
    rows = []
    for job in sorted(records, key=lambda j: (C.SCHEDULES.index(j.rsplit("_e", 1)[0]), int(j.rsplit("_e", 1)[1]))):
        s, e = job.rsplit("_e", 1)
        prm, tr = params[job], records[job]["trace"]
        truth = lambda t, s=s, prm=prm: C.block_state(s, t, prm)  # noqa: E731
        part = scores[job]["partitions"]
        per = {a: [part[f"b{t:02d}:eval"][a] for t in C.SCORED] for a in arms}
        onset = prm.get("onset")
        near = [i for i, t in enumerate(C.SCORED) if onset is not None and onset <= t <= onset + 3]
        ids = []
        for it in tr:
            for x in (json.loads(it["output"]["ident"]) if it["output"]["ident"] else []):
                st = truth(x["alarm"] - 1)
                ids.append({"L": x["L"], "alarm": x["alarm"], "state": st, "key": x["key"], "right": x["key"] == expected_key(st),
                            "accepted": x["key"] is not None, "carry": x["carry"], "class": x["class"], "T": x["T"]})
        sc = [it for it in tr if it["block"] in C.SCORED]
        rows.append({"schedule": s, "episode": int(e), "onset": onset,
                     "errors": {a: sum(per[a]) for a in arms}, "per_block": per,
                     "onset_blocks": {a: sum(per[a][i] for i in near) for a in arms},
                     "sources": {a: [it["output"][f"src_{a}"] for it in sc] for a in ID_ARMS},
                     "off_veto_blocks": sum(it["actions"]["ID"] == "bank:OFF" and it["actions"]["IDK3"] != "bank:OFF" for it in sc),
                     "idk3_action_time_right": sum(it["actions"]["IDK3"] == expected_key(truth(it["block"])) for it in sc),
                     "identifications": ids})
    return rows


def _d(row, arm):
    return row["errors"][arm] - row["errors"]["W0F"]


def _block_max(row, arm):
    return max(a - w for a, w in zip(row["per_block"][arm], row["per_block"]["W0F"]))


def criteria(rows, arm):
    """fb2_analyze.criteria, unchanged."""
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
    """FB2's section 4 reading. F07: the line stops on any failure of the primary, B4 alone included."""
    p = by_arm[C.PRIMARY]
    failed = [k for k in ("B1", "B2", "B3", "B4") if not p[k]["pass"]]
    alt = [a for a in ID_ARMS if a != C.PRIMARY and by_arm[a]["ADVANCE"]] if failed in (["B1"], ["B4"]) else []
    harm = bool({"B2", "B3"} & set(failed))
    return {"ADVANCE": p["ADVANCE"], "failed": failed, "line_stops": bool(failed), "harm_failure": harm,
            "other_arms_passing_reported_only": alt}      # FB2's "alternatives"; with F07 the line stops regardless


def b1_interval(rows, arm=C.PRIMARY):
    u = [r for r in rows if r["schedule"] == "U_IN"]
    gap = np.array([r["errors"]["W0F"] - r["errors"]["ORACLE"] for r in u], float)
    gain = np.array([r["errors"]["W0F"] - r["errors"][arm] for r in u], float)
    rng = np.random.default_rng(BOOT_SEED)
    idx = rng.integers(0, len(u), size=(BOOT_N, len(u)))
    g = gap[idx].sum(axis=1)
    share = np.where(g > 0, gain[idx].sum(axis=1) / np.where(g > 0, g, 1), np.nan)
    ok = share[~np.isnan(share)]
    return {"resamples": BOOT_N, "valid": int(len(ok)), "q025": float(np.quantile(ok, 0.025)) if len(ok) else None,
            "q975": float(np.quantile(ok, 0.975)) if len(ok) else None}


def reported(rows):
    out = {}
    arms = ("W0F", "ORACLE") + ID_ARMS + COMPARATORS
    for s in C.SCHEDULES:
        x = [r for r in rows if r["schedule"] == s]
        ids = [i for r in x for i in r["identifications"]]
        out[s] = {"episodes": len(x), "errors": {a: sum(r["errors"][a] for r in x) for a in arms},
                  "onset_blocks": {a: sum(r["onset_blocks"][a] for r in x) for a in arms},
                  "d_vs_W0F": {a: sum(_d(r, a) for r in x) for a in ID_ARMS + COMPARATORS},
                  "identifications": {f"L{L}": {"n": sum(i["L"] == L for i in ids),
                                                "accepted": sum(i["accepted"] and i["L"] == L for i in ids),
                                                "right": sum(i["right"] and i["L"] == L for i in ids),
                                                "wrong_accepted": sum(i["accepted"] and not i["right"] and i["L"] == L for i in ids)}
                                      for L in (1, 2)},
                  "fallback_blocks": {a: sum(v == "fallback" for r in x for v in r["sources"][a]) for a in ID_ARMS},
                  "off_veto_blocks": sum(r["off_veto_blocks"] for r in x),
                  "idk3_action_time_right_blocks": sum(r["idk3_action_time_right"] for r in x)}
    return out


def admit(b, records, scores, params):
    """-> the FB3 analysis. Refuses (ValueError) if the independent reconstruction disagrees with any record."""
    bad = {}
    for job, rec in records.items():
        s = job.rsplit("_e", 1)[0]
        prm = params[job]
        d = RC.check_episode(rec["trace"], lambda t, s=s, prm=prm: C.block_state(s, t, prm), C.BLOCKS, C.WINDOW,
                             C.FB3_ARMS, C.PLAIN_NOMINAL)
        if d:
            bad[job] = d[:5]
    if bad:
        raise ValueError(f"reconstruction disagrees with the records: {bad}")
    rows = episode_rows(records, scores, params)
    by_arm = {a: criteria(rows, a) for a in ID_ARMS}
    return {"schema": "qshift-fb3-analysis-v1", "label": "development study; Claude's own work, not independently reviewed",
            "estimands": ESTIMANDS, "criteria": by_arm, "decision": decide(by_arm),
            "b1_share_interval_reported_only": b1_interval(rows), "reported": reported(rows), "rows": rows}
