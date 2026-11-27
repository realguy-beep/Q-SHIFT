"""Post hoc FB1 diagnostics (not a protocol criterion): where ID's in-bank harm comes from, and replayed variants.

  python posthoc_fb1.py      # reads results/dev/records; writes results/POSTHOC_FB1.json (write once)

Every variant below takes, in each block, either ID's key or W0F's key. Both arms were decoded on the same evaluation
rows of that block, so the variant's errors are exact for these episodes. The variants were chosen after seeing FB1,
so they are hypotheses for a fresh-seed study, not evidence.
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUN = ROOT / "results" / "dev"
INBANK = ("AA", "AB", "BA", "BB", "S1", "S4", "N_C", "N_OFF", "RX")


def records():
    return sorted((json.loads(p.read_text(encoding="utf-8")) for p in (RUN / "records").glob("*.json")),
                  key=lambda r: (r["schedule"], r["episode"]))


def harm_table(recs):
    """Blocks where ID's key differs from W0F's, grouped by (schedule, W0F key kind, ID key kind, true state is OFF, source)."""
    agg, n = collections.Counter(), collections.Counter()
    for r in recs:
        for b in r["blocks"]:
            k, e = b["keys"], b["errors"]
            if k["ID"] == k["W0F"]:
                continue
            kind = "OFF" if k["ID"] == "bank:OFF" else ("bank" if k["ID"].startswith("bank:") else "class")
            g = (r["schedule"], kind, "OFF" if r["states"][b["block"]] == "OFF" else "burst", b["fb1"]["source"]["ID"])
            agg[g] += e["ID"] - e["W0F"]
            n[g] += 1
    return [{"schedule": g[0], "id_key": g[1], "true_state": g[2], "source": g[3], "blocks": n[g], "d_errors": agg[g]}
            for g in sorted(agg, key=lambda g: (-abs(agg[g]), g))]


def variant(recs, expire, no_off):
    """ID's key is used only within `expire` blocks of its alarm and, if no_off, never when it is bank:OFF."""
    per, worst_ep, worst_bl = collections.Counter(), collections.Counter(), 0
    for r in recs:
        d = 0
        for b in r["blocks"]:
            k, e, a = b["keys"], b["errors"], b["fb1"]["alarm_block"]
            use = a is not None and b["block"] - a < expire and not (no_off and k["ID"] == "bank:OFF")
            v = e["ID"] if use else e["W0F"]
            d += v - e["W0F"]
            worst_bl = max(worst_bl, v - e["W0F"])
        per[r["schedule"]] += d
        worst_ep[r["schedule"]] = max(worst_ep[r["schedule"]], d)
    gap = sum(b["errors"]["W0F"] - b["errors"]["ORACLE"] for r in recs if r["schedule"] == "U_IN" for b in r["blocks"])
    return {"expire": expire, "no_off": no_off, "d_by_schedule": dict(sorted(per.items())),
            "U_IN_gain_share": -per["U_IN"] / gap, "inbank_pooled": sum(per[s] for s in INBANK),
            "inbank_worst_episode": max(worst_ep[s] for s in INBANK), "worst_block": worst_bl}


def main():
    out = ROOT / "results" / "POSTHOC_FB1.json"
    recs = records()
    doc = {"note": "post hoc; variants chosen after seeing FB1; hypotheses only",
           "harm_table": harm_table(recs)[:20],
           "variants": [variant(recs, h, o) for h in (1, 2, 3, 4, 5, 99) for o in (False, True)]}
    with open(out, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(doc, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
