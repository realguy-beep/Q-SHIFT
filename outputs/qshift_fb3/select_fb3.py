"""FB3 (FB3_BUILD_PLAN_DRAFT.md section 2): FB2's selection, unchanged, with the tag "fb3" and FB2's panels excluded
as well as FB1's. The class list is FB1's and FB2's. Structure only; no sampling.

Runs in its own process: it imports ADAPT1-3 and IDENT1, whose `split` module blocks every Stim sampler.

  python select_fb3.py      # writes SELECTION_FB3.json (write once)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
A3 = ROOT.parent / "qshift_adapt3"
if str(A3) not in sys.path:
    sys.path.insert(0, str(A3))
import stage_a as SA  # noqa: E402,I001  (blocks every sampler in this process)
from stage_a import A1, I, R, S  # noqa: E402

OUT = ROOT / "SELECTION_FB3.json"
COUNTS = {"U_IN": 16, "U_OUT4": 12, "U_OUT5": 12}


def builds(sup):
    """Both of re1's decoders build for the support at p0 (DB8 attempt 2 stopped on one that did not)."""
    import db8_config as C
    import re1
    try:
        re1.decoders(C.spec(gate_p=C.P0, measurement_p=C.P0), tuple(sup))
        return True
    except Exception:  # noqa: BLE001  (every construction failure counts as "does not build")
        return False


def key(tag, sups):
    return hashlib.sha256((f"fb3:{tag}:" + json.dumps(sorted(sorted(map(int, x)) for x in sups))).encode()).hexdigest()


def first(tag, items, n):
    """items: [(signature, representative support, all supports)] -> the first n by hash whose decoders build, and the skipped."""
    out, skipped = [], []
    for sig, rep, sups in sorted(items, key=lambda x: key(tag, x[2])):
        if len(out) == n:
            break
        (out if builds(rep) else skipped).append((sig, rep))
    return out, skipped


def select():
    cls4, _ = S.classes(4)
    one, bank = S.single_signatures(), R.bank_signatures()
    names = {v: k for k, v in bank.items()}
    classes = []
    for i, (grp, w, sup, sig) in enumerate(A1.classes_in()):
        flips = {S.signature(x, one)[1] for x in cls4[sig] if len(x) <= 3}
        classes.append({"index": i, "group": grp, "weight": w, "support": list(sup), "bank": names.get(sig),
                        "both_flips": len(flips) == 2, "builds": builds(sup)})
    ins = [(x[3], x[2], cls4[x[3]]) for x in A1.classes_in() if x[0] == "DESIGN_1_3"]
    used5 = {s for g, _, s in SA.outside() if g == "OUT5"}
    out4 = [(s, sup, cls4[s]) for g, sup, s in SA.outside() if g == "OUT4"]
    w5 = SA.weight5()
    out5 = [(s, sorted(v)[0], v) for s, v in w5.items() if s not in used5]
    if len(ins) != 418 or len(out4) != 764 or len(out5) != 796:
        raise AssertionError("candidate counts")
    index = {x[3]: i for i, x in enumerate(A1.classes_in())}
    prior = {}
    for nm in ("qshift_fb1/SELECTION_FB1.json", "qshift_fb2/SELECTION_FB2.json"):
        for p, v in json.loads((ROOT.parent / nm).read_text(encoding="utf-8"))["panels"].items():
            prior.setdefault(p, set()).update(tuple(x["support"]) for x in v)
    excluded = {}
    for p, items in (("U_IN", ins), ("U_OUT4", out4), ("U_OUT5", out5)):
        keep = [x for x in items if tuple(x[1]) not in prior[p]]
        excluded[p] = len(items) - len(keep)
        if excluded[p] != len(prior[p]) or len(prior[p]) != 2 * COUNTS[p]:
            raise AssertionError(f"FB1/FB2 exclusion {p}")
        items[:] = keep
    panels, skipped = {}, {}
    for p, tag, items in (("U_IN", "in", ins), ("U_OUT4", "out4", out4), ("U_OUT5", "out5", out5)):
        got, sk = first(tag, items, COUNTS[p])
        panels[p] = [{"support": list(rep), "class_index": index.get(sig)} for sig, rep in got]
        skipped[p] = [list(rep) for _, rep in sk]
    import db8_config as C
    named = {nm: index.get(S.signature(C.support(nm), one)[0]) for nm in ("A", "B", "C", "D", "E", "UN")}
    return {"classes": classes, "panels": panels, "skipped_not_building": skipped, "named_class_index": named,
            "excluded_fb1_fb2": excluded,
            "rule": "FB1's and FB2's panels removed; then first by SHA-256 of fb3:<panel tag>:<JSON of the class's sorted supports>, skipping a class whose "
                    "decoders do not build; U_OUT5 excludes ADAPT3's 400"}


def main():
    doc = select()
    with open(OUT, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print({p: len(v) for p, v in doc["panels"].items()}, "skipped", {p: len(v) for p, v in doc["skipped_not_building"].items()},
          "classes not building", sum(not c["builds"] for c in doc["classes"]), "both flips", sum(c["both_flips"] for c in doc["classes"]))


if __name__ == "__main__":
    main()
