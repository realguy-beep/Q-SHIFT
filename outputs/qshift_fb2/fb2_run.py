"""FB2 development run: FB1's ID arm and the IDK arms (PROTOCOL_FB2.md) in DB8's loop, unchanged from FB1.
Development only.

  python fb2_run.py fidelity --ref-archives <folder> --fb1-archives <folder>   # DB6 BB_e0, U_e0 and FB1 RX_e1 re-run
  python fb2_run.py freeze                             # FB2_FREEZE.json (portable; runtime identity)
  python fb2_run.py run --expected-head <sha> [--workers 6]   # the single FB2 attempt

The per-block loop is DB8's episode_job plus the lines marked "# FB1" only (tested). Run protections are v8 runkit's.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

import fb2_config as C  # noqa: I001  (DB8's config and extensions, then FB2's; puts DB6 .. DB1, AD2/AD3 and v8 on sys.path)
import db2_core as G  # noqa: E402
import db4_core as F  # noqa: E402
import db6_core as L6  # noqa: E402
import db8_core as L8  # noqa: E402
import db8_run as R8  # noqa: E402
import fb2_core as FC  # noqa: E402
import runkit as RK  # noqa: E402

ROOT = C.ROOT
WORK = ROOT / "work"
FREEZE = ROOT / "FB2_FREEZE.json"
FREEZE_REL = "outputs/qshift_fb2/FB2_FREEZE.json"
RUN_DIR = WORK / "dev"
RESULTS_REL = "outputs/qshift_fb2/results"
FID_EPISODES = (("BB", 0), ("U", 0))
FID_REQUIRE = {("U", 0): "ID"}          # the unknown episode must exercise an identification


def _training():
    return json.loads((C.DB1 / "TRAINING.json").read_text(encoding="utf-8"))


def _setup(mode, s, e):
    """-> (truth(t), seed(t, part), n_eval, params, true_changes)."""
    if mode == "fidelity":
        C6 = C.C6
        sd = json.loads((C.DB6 / "DB6_SEEDS.json").read_text(encoding="utf-8"))["seeds"]
        prm = C6.episode_params(s, e, int(sd[f"db6:params:{s}:e{e}"]))
        return (lambda t: C6.block_state(s, t, prm)), (lambda t, p: int(sd[C6.block_key(s, e, t, p)])), \
            C.EVAL_PER_BLOCK, prm, C6.changes(s, prm)
    if mode not in ("fb2", "fb1ref"):
        raise ValueError(mode)
    ns = mode[:3]
    if mode == "fb1ref" and s in C.UNKNOWN_EP:
        raise ValueError("FB1 reference episodes are in-bank only (FB2's unknown panels differ)")
    src = ROOT.parent / "qshift_fb1" / "FB1_SEEDS.json" if ns == "fb1" else ROOT / "FB2_SEEDS.json"
    sd = json.loads(src.read_text(encoding="utf-8"))["seeds"]
    prm = C.episode_params(s, e, int(sd[f"{ns}:params:{s}:e{e}"]))
    return (lambda t: C.block_state(s, t, prm)), (lambda t, p: int(sd[C.block_key(s, e, t, p, ns)])), \
        C.EVAL_PER_BLOCK, prm, C.changes(s, prm)


_bank_arm = R8._bank_arm


def episode_job(args):
    mode, s, e, run = args
    import ad2
    import ad3
    import db_core as D
    import mm_contract as K
    import re1
    from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
    run = Path(run)
    out = run / "records" / f"{s}_e{e}.json"
    if out.exists():
        raise SystemExit(f"{out.name} exists")
    truth, seed, n_eval, prm, true_ch = _setup(mode, s, e)
    tr = _training()
    tpl = {k: np.array(v) for k, v in tr["templates"].items()}
    tau_fit, risk, static = tr["tau_fit"], tr["risk"], tr["static_key"]
    t0 = time.perf_counter()
    classes = K.B.load_classes()
    p0 = C.spec(gate_p=C.P0, measurement_p=C.P0)
    a_nom = m.build_matching(m.build_decomposed_dem(m.build_base_circuit(C.spec(**C.NOMINAL))))
    models = {ad2.NOMKEY: (C.spec(**C.NOMINAL), None)}
    for st in C.STATES + ("E",):
        models["bank:" + st] = (p0, C.support(st))
    for st in C.NEW_UNKNOWN:                                      # DB8: models for the new unknown supports
        models["bank:" + st] = (p0, C.support(st))
    for st in C.FB1_STATES:  # FB1
        models["bank:" + st] = (p0, C.support(st))  # FB1
    decs, seeds_used = {}, {}
    dets, labx, laby, cnt = [], [], [], []
    seg0, changes, gs, library = 0, [], {}, {}
    prev = {a: "bank:" + static for a in C.BANK_ARMS}
    cb_prev = static                                              # DB8: CB's own previous key
    ident = FC.Ident()  # FB1
    fb = FC.Episode(ident, C.CLASSES)  # FB1
    idarms = {a: FC.IdArm(**v) for a, v in C.ID_ARMS.items()}  # FB1
    w0f_hist, fb_a = {}, None  # FB1
    trk = G.Tracker()
    n_alarms_seen = 0
    blocks, bits = [], {}
    dec_s = est_s = 0.0
    for t in range(C.BLOCKS):
        if t >= 2:                                       # change test for block u = t-1 (AD3's, shared)
            u = t - 1
            k0, n0 = ad3.pool(cnt[ad3.segment_lo(seg0, u):u])
            gs[u] = ad3.g_stat(*cnt[u], k0, n0)
            if gs[u] > C.AD3_TAU:
                seg0 = u
                changes.append(u)
        for part, nrow in (("det", C.DET_PER_BLOCK), ("lab", C.LAB_PER_BLOCK)):
            sd = seed(t, part)
            seeds_used[f"b{t:02d}:{part}"] = sd
            x, y = D.sample(truth(t), nrow, sd)
            if part == "det":
                dets.append(x)
                cnt.append(ad3.counts(x))
            else:
                labx.append(x)
                laby.append(y)
        if t < C.WINDOW:
            continue
        te = time.perf_counter()
        truth_sup = C.support(truth(t - 1))
        t_idx, t_flip = ad3._truth(classes, truth_sup)
        w0 = t - C.WINDOW
        model, sup, est = ad2.estimate(dets[w0:t], labx[w0:t], laby[w0:t], classes, truth_sup)
        k_ad = ad2.model_key(est, sup)
        models.setdefault(k_ad, (model, sup))
        # ---- AD3 (verbatim from DB1's episode_job, M = 6)
        seg_len = t - seg0
        src, k3, e3, store = None, None, None, None
        if seg_len >= C.WINDOW:
            src, k3, e3 = "window", k_ad, dict(est)
            if not est["flagged"]:
                store = (k_ad, model, sup, est, ad3.pool(cnt[w0:t]))
        else:
            kk, nn = ad3.pool(cnt[seg0:t])
            hit = ad3.recall(library, kk, nn, C.AD3_TAU)
            if hit is not None:
                ent = library[hit[1]]
                ci, fl = ent["est"]["class_index"], ent["est"]["flip"]
                src, k3 = "recall", ent["key"]
                models.setdefault(k3, (ent["model"], ent["sup"]))
                e3 = {"flagged": False, "class_index": ci, "flip": fl, "true_class": t_idx,
                      "learned_correct": bool(t_idx is not None and ci == t_idx and fl == t_flip),
                      "p_hat": ent["est"]["p_hat"], "b_hat": ent["est"]["b_hat"], "recall_g": hit[0]}
            if src is None:
                src, k3, e3 = "ad_fallback", k_ad, dict(est)
        if store is not None:
            kx, mx, sx, ex, (kc, nc) = store
            library[ad3._ident(ex)] = {"key": kx, "model": mx, "sup": sx, "est": ex, "k": kc, "n": nc}
        e3.update({"source": src, "seg0": seg0, "seg_len": seg_len})
        # ---- bank arms (segment = AD3's segment, at most the last 6 blocks)
        lo = ad3.segment_lo(seg0, t)
        L = t - lo
        kseg, nseg = ad3.pool(cnt[lo:t])
        gf = {st: D.g_fit(kseg, nseg, tpl[st]) for st in C.STATES}
        name = lambda k: k.split(":", 1)[1] if k.startswith("bank:") else None   # noqa: E731
        kb, P = D.bank_decide(gf, L, tau_fit, risk, name(prev["BANK"]))
        alarm = len(changes) > n_alarms_seen
        n_alarms_seen = len(changes)
        trk.observe(P, alarm)
        snap = trk.snapshot()
        kn_arm = {"BANK": kb}
        for arm, (gm, kap) in C.CANDIDATES.items():
            kn_arm[arm] = G.gate(P, risk, trk, name(prev[arm]), gm, kap)
        trk.commit(P)
        keys, srcs = {}, {}
        for arm, kn in kn_arm.items():
            keys[arm], srcs[arm] = F.fallback_key(kn, est, k_ad, prev[arm], static) if arm in C.FALLBACK_ARMS \
                else _bank_arm(kn, est, k_ad, prev[arm])
        prev.update(keys)
        la = L6.lookahead(cnt, seg0, t, tpl, tau_fit)               # DB6: block t's detection rows only
        for arm, base in C.LA_ARMS.items():
            keys[arm], srcs[arm] = L6.la_key(keys.get(base, "bank:" + static), la)
        for arm, base in C.LA2_ARMS.items():
            keys[arm], srcs[arm] = L6.la_key(keys[base], la, gated=False)
        gf1 = L8.single_fit(cnt, t, tpl)                            # DB8: block t's detection rows only
        keys["LA_R1"], srcs["LA_R1"] = L8.rule_key(keys["W0F"], la, gf1, None)
        keys["LA_R2"], srcs["LA_R2"] = L8.rule_key(keys["W0F"], la, gf1, C.R2_CAP)
        keys["LA_R2_170"], srcs["LA_R2_170"] = L8.rule_key(keys["W0F"], la, gf1, C.R2_CAP_SECONDARY)
        keys["CB"], srcs["CB"], cb_prev = L8.cb_key(gf1, tau_fit, risk, cb_prev, keys["W0F"])
        keys.update({a: "bank:" + a[4:] for a in C.FIX_ARMS})
        w0f_hist[t] = keys["W0F"]  # FB1
        if alarm:  # FB1
            fb.at_alarm(t, cnt, w0f_hist.get(t - 2, "bank:" + static))  # FB1
            fb_a = t  # FB1
        for arm, ia in idarms.items():  # FB1
            keys[arm], srcs[arm] = ia.step(t, alarm, keys["W0F"], lambda n_blocks: fb.decision(fb_a, dets, n_blocks))  # FB1
        for k in sorted({keys[a] for a in idarms if keys[a].startswith("class:")}):  # FB1
            models.setdefault(k, (p0, tuple(C.CLASSES[int(k[6:])]["support"])))  # FB1
        est_s += time.perf_counter() - te
        st_t = truth(t)
        arm_key = {**keys, "AD3": k3, "STATIC": "bank:" + static, "ORACLE": "bank:" + st_t}
        x, y = D.sample(st_t, n_eval, seed(t, "eval"))
        seeds_used[f"b{t:02d}:eval"] = seed(t, "eval")
        td = time.perf_counter()
        preds = {}
        for k in dict.fromkeys(arm_key.values()):
            if k not in decs:
                decs[k] = re1.decoders(*models[k])
            preds[k] = re1.predict(decs[k][0], x, "l2") != y
        err = {a: preds[k] for a, k in arm_key.items()}
        err["A_nominal"] = re1.predict(a_nom, x, "plain") != y
        dec_s += time.perf_counter() - td
        errs = {}
        for a in C.ARMS:
            errs[a] = int(err[a].sum())
            bits[f"b{t:02d}_{a}"] = np.packbits(err[a])
        acc = {a: D.acceptable(models[k][1], st_t, classes) for a, k in arm_key.items()}
        blocks.append({"block": t, "state": st_t, "estimate": est, "estimate_ad3": ad2._jsonable(e3),
                       "g_prev": gs.get(t - 1), "seg0": seg0, "L": L, "gfit": {k: round(v, 3) for k, v in gf.items()},
                       "plausible": P, "alarm": alarm, "tracker": snap, "keys": arm_key,
                       "source": {**srcs, "AD3": src}, "acceptable": acc,
                       "burst_action": {a: models[k][1] is not None for a, k in arm_key.items()}, "errors": errs})
        blocks[-1]["lookahead"] = la
        blocks[-1]["db8"] = {"gf1": gf1}
        blocks[-1]["fb1"] = {"source": {a: srcs[a] for a in idarms}, "alarm_block": fb_a}  # FB1
        keep = {k for k in models if k.startswith("bank:")} | {ad2.NOMKEY, k_ad, k3} | set(keys.values()) | \
            {v["key"] for v in library.values()}
        decs = {k: v for k, v in decs.items() if k in keep}
        models = {k: v for k, v in models.items() if k in keep}
    (run / "archives").mkdir(parents=True, exist_ok=True)
    arc = run / "archives" / f"{s}_e{e}.npz"
    np.savez_compressed(arc, **bits)
    rec = {"schedule": s, "episode": e, "mode": mode, "params": prm, "states": [truth(t) for t in range(C.BLOCKS)],
           "true_changes": true_ch, "arms": list(C.ARMS), "eval_per_block": n_eval, "seeds": seeds_used,
           "static_key": static, "changes_detected": changes, "g": {str(k): v for k, v in sorted(gs.items())},
           "blocks": blocks, "archive": f"archives/{arc.name}",
           "archive_sha256": hashlib.sha256(arc.read_bytes()).hexdigest(),
           "timing": {"decode_s": round(dec_s, 1), "control_s": round(est_s, 1)},
           "seconds": round(time.perf_counter() - t0, 1)}
    rec["fb1"] = {"identifications": fb.log}  # FB1
    ident.close()  # FB1
    import studykit as SK
    SK.write_once_json(out, ad2._jsonable(rec))
    return out.name


# ------------------------------------------------------------------ input tracing (for the portable freeze)
def traced_job(args):
    import studykit as SK
    repo, work = SK.REPO.resolve(), WORK.resolve()
    seen = set()

    def hook(ev, a):
        if ev == "open" and a and isinstance(a[0], (str, Path)):
            try:
                p = Path(a[0]).resolve()
            except (OSError, ValueError):
                return
            if p.is_relative_to(repo) and not p.is_relative_to(work):
                seen.add(p)

    sys.addaudithook(hook)
    name = episode_job(args)
    mods = {Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
    seen |= {p for p in mods if p.is_relative_to(repo) and p.suffix == ".py"}
    return name, sorted(p.relative_to(repo).as_posix() for p in seen if p.is_file())


# ------------------------------------------------------------------ fidelity (section 6, step 3)
def fb1_checks(rec):
    """ID arms equal W0F before the first alarm; -> (equal before the first alarm, ID blocks that used an identification)."""
    first = next((b["block"] for b in rec["blocks"] if b["alarm"]), None)
    same = all(b["keys"][a] == b["keys"]["W0F"] for b in rec["blocks"] if first is None or b["block"] < first for a in C.ID_ARMS)
    used = sum(b["fb1"]["source"]["ID"] in ("id1", "id2", "held") for b in rec["blocks"])
    return same, used


FB1_REF = ("RX", 1)                      # FB1 dev episode re-run on FB1's seeds (section 5, step 3)


def replay(ref, arm):
    """-> (keys, errors) per block that arm `arm` gives on FB1 record `ref`, from FB1's ID and W0F (posthoc_fb1's rule)."""
    spec = C.ID_ARMS[arm]
    keys, errs = [], []
    for b in ref["blocks"]:
        k, e, a = b["keys"], b["errors"], b["fb1"]["alarm_block"]
        use = a is not None and (spec.get("expire") is None or b["block"] - a < spec["expire"]) and             not (spec.get("no_off") and k["ID"] == "bank:OFF")
        keys.append(k["ID"] if use else k["W0F"])
        errs.append(e["ID"] if use else e["W0F"])
    return keys, errs


def compare_fb1(mine, ref, za, zb):
    """FB1 record vs the same episode run here: top level, every common arm's keys, errors and bits, the identification log,
    and each IDK arm against the replay of FB1's record."""
    top = ("schedule", "episode", "params", "states", "true_changes", "seeds", "static_key", "changes_detected", "g")
    d = {"top_level": all(mine[k] == ref[k] for k in top)}
    common = [a for a in ref["arms"] if a in mine["arms"]]
    d["common_arms_cover_db8_and_id"] = set(C.C8.ARMS) | {"ID"} <= set(common)
    d["keys_and_errors"] = len(mine["blocks"]) == len(ref["blocks"]) and all(
        x["keys"].get(a) == y["keys"].get(a) and x["errors"][a] == y["errors"][a]
        for x, y in zip(mine["blocks"], ref["blocks"]) for a in common)
    d["archive_bits"] = all(np.array_equal(za[f"b{b['block']:02d}_{a}"], zb[f"b{b['block']:02d}_{a}"])
                            for b in ref["blocks"] for a in common)
    d["identifications"] = mine["fb1"]["identifications"] == ref["fb1"]["identifications"]
    for arm in C.ID_ARMS:
        if arm != "ID":
            k, e = replay(ref, arm)
            d[f"{arm}_equals_replay"] = [b["keys"][arm] for b in mine["blocks"]] == k and                 [b["errors"][arm] for b in mine["blocks"]] == e
    return d


def cmd_fidelity(ref_archives, fb1_archives):
    """DB6 dev BB_e0 and U_e0 with their DB6 seeds, and FB1 dev RX_e1 with FB1's seeds. The archive folders are local
    (not committed); each archive is bound to its committed record by SHA-256."""
    import studykit as SK
    ref_archives, fb1_archives = Path(ref_archives), Path(fb1_archives)
    run = WORK / "fidelity"
    (run / "records").mkdir(parents=True, exist_ok=False)
    js = [("fidelity", s, e, str(run)) for s, e in FID_EPISODES] + [("fb1ref", *FB1_REF, str(run))]
    with get_context("spawn").Pool(len(js)) as pool:
        tr = pool.map(traced_job, js)
    res, inputs = {"episodes": {}}, set()
    for (s, e), (_, files) in zip(FID_EPISODES, tr):
        inputs |= set(files)
        mine = json.loads((run / "records" / f"{s}_e{e}.json").read_text(encoding="utf-8"))
        ref = json.loads((C.DB6 / "results" / "dev" / "records" / f"{s}_e{e}.json").read_text(encoding="utf-8"))
        arc = ref_archives / Path(ref["archive"]).name
        if hashlib.sha256(arc.read_bytes()).hexdigest() != ref["archive_sha256"]:
            raise SystemExit(f"{arc.name} is not DB6's archive")
        d = R8.compare_db6(mine, ref, np.load(run / mine["archive"]), np.load(arc))
        same, used = fb1_checks(mine)
        d["id_equals_w0f_before_first_alarm"] = same
        need = FID_REQUIRE.get((s, e))
        d["pass"] = all(d.values()) and (need is None or used > 0)
        res["episodes"][f"DB6 dev {s}_e{e}"] = {**{k: bool(v) for k, v in d.items()}, "id_blocks_from_identification": used,
                                                "reference_archive_sha256": ref["archive_sha256"], "seconds": mine["seconds"]}
    s, e = FB1_REF
    inputs |= set(tr[-1][1])
    mine = json.loads((run / "records" / f"{s}_e{e}.json").read_text(encoding="utf-8"))
    ref = json.loads((ROOT.parent / "qshift_fb1" / "results" / "dev" / "records" / f"{s}_e{e}.json").read_text(encoding="utf-8"))
    arc = fb1_archives / Path(ref["archive"]).name
    if hashlib.sha256(arc.read_bytes()).hexdigest() != ref["archive_sha256"]:
        raise SystemExit(f"{arc.name} is not FB1's archive")
    d = compare_fb1(mine, ref, np.load(run / mine["archive"]), np.load(arc))
    d["pass"] = all(d.values())
    res["episodes"][f"FB1 dev {s}_e{e}"] = {**{k: bool(v) for k, v in d.items()},
                                            "reference_archive_sha256": ref["archive_sha256"], "seconds": mine["seconds"]}
    res["compared"] = ("DB8's compare_db6: top-level " + ", ".join(R8.TOP) + "; every block's DB6 fields and DB6-arm entries; "
                       "every DB6-arm archive array bit for bit. FB1: ID arms equal W0F before the first alarm; U_e0 uses an "
                       "identification. FB2: FB1 dev RX_e1 on FB1's seeds equals FB1's record (top level, every common "
                       "arm's keys, errors and archive bits, the identification log), and each IDK arm equals the replay "
                       "of FB1's record")
    res["traced_inputs"] = sorted(inputs)
    res["all_pass"] = all(v["pass"] for v in res["episodes"].values())
    SK.write_once_json(ROOT / "FIDELITY.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "traced_inputs"}, indent=1), len(inputs), "inputs traced")


# ------------------------------------------------------------------ portable freeze
TEXT, SEAL_MARKERS, _norm_sha, _git, _blob = R8.TEXT, R8.SEAL_MARKERS, R8._norm_sha, R8._git, R8._blob
OWN = ("PROTOCOL_FB2.md", "BUILD_NOTES.md", "SELECTION_FB2.json", "FB2_SEEDS.json", "FIDELITY.json", "TIMING.json",
       "fb2_config.py", "fb2_core.py", "fb2_run.py", "fb2_analyze.py", "ident_child.py", "select_fb2.py", "prepare_fb2.py",
       "tests/test_fb2.py")
FB1_OWN = ("FB1_SEEDS.json", "SELECTION_FB1.json", "results/dev/records/RX_e1.json", "FB1_RESULTS.md",
           "results/POSTHOC_FB1.json")


def child_files():
    """The identification process's inputs: ADAPT3 stage B's frozen file list, its freeze and its committed thresholds."""
    a3 = ROOT.parent / "qshift_adapt3"
    fz = json.loads((a3 / "ADAPT3B_FREEZE.json").read_text(encoding="utf-8"))
    return set(fz["files"]) | {"outputs/qshift_adapt3/ADAPT3B_FREEZE.json", "outputs/qshift_adapt3/results/analysisB1/TABLE.json"}


def freeze_files():
    fid = json.loads((ROOT / "FIDELITY.json").read_text(encoding="utf-8"))
    ls = _git(["ls-files"] + [f"outputs/qshift_decoder_bank_v{i}" for i in range(1, 10)]).split()
    fs = {f for f in ls if f.endswith(".py")} | set(fid["traced_inputs"]) | child_files()
    fs = {f for f in fs if "/work/" not in f and "__pycache__" not in f and not f.endswith(".pyc")}
    fs |= {f"outputs/qshift_adaptive_robust_v1/{n}_BURSTS.json" for n in ("BRE", "BRS", "BRT")}
    fs |= {f"outputs/qshift_fb2/{n}" for n in OWN} | {f"outputs/qshift_fb1/{n}" for n in FB1_OWN}
    bad = [f for f in fs if any(m in Path(f).name for m in SEAL_MARKERS)]
    if bad:
        raise SystemExit(f"sealed-looking inputs: {bad}")
    return sorted(fs)


def check_freeze(fz):
    import studykit as SK
    return [rel for rel, h in fz["files"].items()
            if not (SK.REPO / rel).is_file() or _norm_sha(rel, (SK.REPO / rel).read_bytes()) != h or _norm_sha(rel, _blob(rel)) != h]


def cmd_freeze():
    import studykit as SK
    if not json.loads((ROOT / "FIDELITY.json").read_text(encoding="utf-8"))["all_pass"]:
        raise SystemExit("fidelity did not pass")
    if not SK.tree_clean():
        raise SystemExit("commit everything first")
    hashes = {}
    for rel in freeze_files():
        w, b = _norm_sha(rel, (SK.REPO / rel).read_bytes()), _norm_sha(rel, _blob(rel))
        if w != b:
            raise SystemExit(f"working copy differs from HEAD: {rel}")
        hashes[rel] = b
    dec = {k: getattr(C, k) for k in ("B1_GAP_SHARE", "B1_ALPHA", "UNKNOWN_EPISODE_CAP", "BLOCK_CAP", "INBANK_EPISODE_CAP", "PRIMARY")}
    dec.update(B2_PANELS=list(C.B2_PANELS), NULL_PANELS=list(C.NULL_PANELS), ID_ARMS=C.ID_ARMS)
    doc = {"schema": "qshift-fb2-freeze-v1", "study": "FB2-dev", "files": hashes, "file_count": len(hashes),
           "code_head": SK.git_head(), "runtime": RK.runtime_identity(),
           "hash_rule": "sha256 of the committed blob with CRLF->LF for text suffixes " + ",".join(sorted(TEXT)),
           "binding": "the run requires HEAD = the commit adding this file, whose parent is code_head and which changes only "
                      "this file (runkit.check_revision), plus the exact runtime above",
           "states": {k: list(v) for k, v in C.FB1_STATES.items()}, "decision": dec, "episodes": C.EPISODES}
    SK.write_once_json(FREEZE, doc)
    print(len(hashes), "files frozen")


# ------------------------------------------------------------------ the FB2 run
def _outputs(name):
    return (f"archives/{name}.npz", f"records/{name}.json")


def _prepare_run(run):
    for rel in _outputs("x"):
        (Path(run) / rel).parent.mkdir(parents=True, exist_ok=True)


def cmd_run(expected_head, workers):
    if not FREEZE.exists():
        raise SystemExit(f"no {FREEZE.name}")
    fz = json.loads(FREEZE.read_text(encoding="utf-8"))
    RK.check_revision(expected_head, FREEZE_REL, fz["code_head"], _git, (RESULTS_REL,))
    bad = RK.check_runtime(fz["runtime"])
    if bad:
        raise SystemExit(f"runtime differs from the freeze: {bad}")
    bad = check_freeze(fz)
    if bad:
        raise SystemExit(f"frozen files changed: {bad}")
    if not json.loads((ROOT / "FIDELITY.json").read_text(encoding="utf-8"))["all_pass"]:
        raise SystemExit("fidelity did not pass")
    run = RUN_DIR
    RK.Reservation(run, {"head": expected_head, "workers": workers})
    _prepare_run(run)
    jobs = [(f"{s}_e{e}", ("fb2", s, e, str(run))) for s in C.SCHEDULES for e in range(C.EPISODES[s])]
    jobs.sort(key=lambda j: j[1][1] in C.NULL_SCHED)
    RK.run_jobs(jobs, episode_job, run, _outputs, workers=workers, timeout=20_000)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fidelity", "freeze", "run"])
    ap.add_argument("--expected-head")
    ap.add_argument("--ref-archives")
    ap.add_argument("--fb1-archives")
    ap.add_argument("--workers", type=int, default=6)
    x = ap.parse_args()
    if x.cmd == "fidelity":
        if not (x.ref_archives and x.fb1_archives):
            raise SystemExit("--ref-archives and --fb1-archives are required")
        cmd_fidelity(x.ref_archives, x.fb1_archives)
    elif x.cmd == "freeze":
        cmd_freeze()
    else:
        if not x.expected_head:
            raise SystemExit("--expected-head is required")
        cmd_run(x.expected_head, x.workers)
