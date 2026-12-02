"""FB3 (P1-08): an independent reconstruction of the recorded decisions, from the trace alone.

It does not import fb2_core or the controller. From each episode's trace it recomputes, block by block:
  - the alarm block: the latest scored block whose `alarm` is true (none before the first);
  - IDK3, IDK2 and IDK from the recorded ID and W0F keys and the alarm block, by the rule of PROTOCOL_FB2.md section 2
    (ID's key if an alarm block a exists, t - a < H and ID's key is not bank:OFF; else W0F's; IDK has no H);
  - the fixed arms: STATIC is one bank key for the whole episode, A_nominal is the plain nominal key;
  - ORACLE: "bank:" + the true state at t, from the frozen episode parameters;
  - the schema: one item per block 0..BLOCKS-1, actions only on scored blocks, exactly the frozen arms;
  - before the first alarm every ID arm equals W0F.
-> a list of differences (empty when everything agrees)."""
from __future__ import annotations

RULES = {"IDK3": 3, "IDK2": 2, "IDK": None}


def idk_key(t, a, k_id, k_w0f, h):
    use = a is not None and (h is None or t - a < h) and k_id != "bank:OFF"
    return k_id if use else k_w0f


def check_episode(trace, truth, blocks, window, arms, plain_nominal):
    bad = []
    if [i["block"] for i in trace] != list(range(blocks)):
        return ["blocks are not exactly 0..BLOCKS-1"]
    a, static = None, None
    for it in trace:
        t, act, out = it["block"], it["actions"], it["output"]
        if t < window:
            if act:
                bad.append(f"b{t}: actions before the first scored block")
            continue
        if set(act) != set(arms):
            bad.append(f"b{t}: arms {sorted(act)}")
            continue
        if out["alarm"]:
            a = t
        if out["alarm_block"] != (-1 if a is None else a):
            bad.append(f"b{t}: alarm_block {out['alarm_block']} but the alarms give {a}")
        for arm, h in RULES.items():
            want = idk_key(t, a, act["ID"], act["W0F"], h)
            if act[arm] != want:
                bad.append(f"b{t}: {arm} {act[arm]} != {want}")
        if a is None and act["ID"] != act["W0F"]:
            bad.append(f"b{t}: ID differs from W0F before the first alarm")
        static = static or act["STATIC"]
        if act["STATIC"] != static or not static.startswith("bank:"):
            bad.append(f"b{t}: STATIC changed")
        if act["A_nominal"] != plain_nominal:
            bad.append(f"b{t}: A_nominal {act['A_nominal']}")
        if act["ORACLE"] != "bank:" + truth(t):
            bad.append(f"b{t}: ORACLE {act['ORACLE']} is not the true state {truth(t)}")
    return bad
