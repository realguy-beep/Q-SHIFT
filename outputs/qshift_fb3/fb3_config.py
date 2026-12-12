"""FB3 configuration (outputs/qshift_fb3_plan_v1/FB3_BUILD_PLAN_DRAFT.md): FB2's configuration, unchanged, with FB3's
panels (SELECTION_FB3.json), fresh "fb3:" seeds and the FB3 arm list. Development only; no seal read.

FB2's docstring follows; every rule in it holds for FB3 with "FB2" read as "FB3".

Everything is DB8's (db8_config: DB6's bank, generators and overlays, and DB8's support/truth extensions), plus:
  - the ID arms (section 2), appended after DB8's arms;
  - the unknown panels U_IN, U_OUT4, U_OUT5 from SELECTION_FB2.json (select_fb2.py) and U_NEAR (X09, as DB8);
  - support(name) also knows the FB1 states; the class-truth lookup returns (None, None) for a support outside the
    learner catalogue. Truth feeds correctness diagnostics only, never a decision (sampler-free test);
  - fresh "fb2:" seeds (block_key(..., ns="fb1") gives FB1's keys, for the FB1 fidelity episode only).
The name FB1_STATES is kept so that the loop's marked lines stay FB1's, byte for byte.
This module never imports ADAPT or IDENT1 code: their `split` module blocks the Stim sampler this process needs."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
V9 = ROOT.parent / "qshift_decoder_bank_v9"
FB2 = ROOT.parent / "qshift_fb2"
for _p in (V9, FB2):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import db8_config as C8  # noqa: E402  (installs DB8's support/truth extensions; DB6 .. DB1 on sys.path)
import db_config as DC  # noqa: E402
import mm_contract as K  # noqa: E402

C6, C4 = C8.C6, C8.C4
DB1, DB6 = C8.DB1, C8.DB6
BLOCKS, WINDOW, SCORED = C8.BLOCKS, C8.WINDOW, C8.SCORED
DET_PER_BLOCK, LAB_PER_BLOCK, EVAL_PER_BLOCK = C8.DET_PER_BLOCK, C8.LAB_PER_BLOCK, C8.EVAL_PER_BLOCK
STATES, PARTS, NULL_SCHED = C8.STATES, C8.PARTS, C8.NULL_SCHED
spec, P0, NOMINAL, AD3_TAU = C8.spec, C8.P0, C8.NOMINAL, C8.AD3_TAU
CANDIDATES, FALLBACK_ARMS, BANK_ARMS = C8.CANDIDATES, C8.FALLBACK_ARMS, C8.BANK_ARMS
LA_ARMS, LA2_ARMS, RULE_ARMS, FIX_ARMS = C8.LA_ARMS, C8.LA2_ARMS, C8.RULE_ARMS, C8.FIX_ARMS
R2_CAP, R2_CAP_SECONDARY = C8.R2_CAP, C8.R2_CAP_SECONDARY
NEW_UNKNOWN = C8.NEW_UNKNOWN

SELECTION = json.loads((ROOT / "SELECTION_FB3.json").read_text(encoding="utf-8"))
CLASSES = SELECTION["classes"]

# ---- states: <panel tag><nn> -> support
TAGS = {"U_IN": "IN", "U_OUT4": "O4", "U_OUT5": "O5"}
FB1_STATES = {f"{TAGS[p]}{i:02d}": tuple(x["support"]) for p, xs in SELECTION["panels"].items() for i, x in enumerate(xs)}
FB1_STATES["UN"] = tuple(C8.NEW_UNKNOWN["UN"])
OUTSIDE = {tuple(sorted(v)) for k, v in FB1_STATES.items() if k[:2] in ("O4", "O5")}

_support8 = C8.support
_truth8 = K.B.truth


def support(name):
    if name in FB1_STATES:
        return FB1_STATES[name]
    return _support8(name)


def truth(classes, sup):
    try:
        return _truth8(classes, sup)
    except KeyError:
        if tuple(sorted(int(q) for q in sup)) in OUTSIDE:
            return (None, None)                       # outside the learner catalogue: no class (diagnostics only)
        raise


DC.support = support
K.B.truth = truth

# ---- arms: DB8's, then the ID arms (section 2)
ID_ARMS = {"ID": {"fallback": "w0f"},
           "IDK3": {"fallback": "w0f", "expire": 3, "no_off": True},
           "IDK2": {"fallback": "w0f", "expire": 2, "no_off": True},
           "IDK": {"fallback": "w0f", "no_off": True}}
ARMS = C8.ARMS + tuple(ID_ARMS)

# ---- panels (section 3)
INBANK = {"AA": 2, "AB": 3, "BA": 3, "BB": 3, "S1": 2, "S4": 2, "N_C": 2, "N_OFF": 4, "RX": 3}
UNKNOWN_EP = {"U_IN": 16, "U_OUT4": 12, "U_OUT5": 12, "U_NEAR": 8}
EPISODES = {**INBANK, **UNKNOWN_EP}
SCHEDULES = tuple(EPISODES)


def episode_params(s, e, rng_seed):
    if s in UNKNOWN_EP:
        import numpy as np
        x = "UN" if s == "U_NEAR" else f"{TAGS[s]}{e:02d}"
        return {"onset": int(np.random.default_rng(rng_seed).integers(8, 13)), "x": x}     # DB1's U rule
    return C6.episode_params(s, e, rng_seed)


def block_state(s, t, prm):
    if s in UNKNOWN_EP:
        return "A" if t < prm["onset"] else prm["x"]
    return C6.block_state(s, t, prm)


def changes(s, prm):
    st = [block_state(s, t, prm) for t in range(BLOCKS)]
    return [t for t in range(1, BLOCKS) if st[t] != st[t - 1]]


def block_key(s, e, t, part, ns="fb3"):
    return f"{ns}:{s}:e{e}:b{t:02d}:{part}"


def all_keys():
    ks = [f"fb3:params:{s}:e{e}" for s in SCHEDULES for e in range(EPISODES[s])]
    return ks + [block_key(s, e, t, p) for s in SCHEDULES for e in range(EPISODES[s]) for t in range(BLOCKS) for p in PARTS]


# ---- predeclared reading (section 4)
B1_GAP_SHARE, B1_ALPHA = 0.50, 0.05
B2_PANELS = ("U_OUT4", "U_OUT5")
UNKNOWN_EPISODE_CAP, BLOCK_CAP, INBANK_EPISODE_CAP = 12, 24, 24
NULL_PANELS = ("N_OFF", "N_C")
PRIMARY = "IDK3"


# ---- FB3: the arms the run decodes (plan section 1). Every key is computed by FB2's loop lines, unchanged; the run
# decodes only these. ORACLE comes from the episode's truth through the separate `reference` entry, never from the
# controller. STATIC (the training-selected static key) and A_nominal (plain PyMatching at the nominal model, the
# baseline AGENTS.md names) are the plan's fixed comparators, with AD3; they are reported only.
FB3_ARMS = ("W0F", "ID", "IDK3", "IDK2", "IDK", "AD3", "STATIC", "A_nominal", "ORACLE")
CONTROLLER_ARMS = FB3_ARMS[:-1]
REFERENCE_ARMS = ("ORACLE",)
PLAIN_NOMINAL = "plain:nominal"                        # A_nominal's key: re1.predict(a_nom, x, "plain")
FIDELITY_ARMS = FB3_ARMS                               # F03: the exact arms every fidelity check compares
