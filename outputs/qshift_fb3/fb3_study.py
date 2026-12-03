"""FB3 study module: the P3 runner's entry points for FB2's IDK3 replication (outputs/qshift_fb3_plan_v1/).

Development only; not independently reviewed; no seal read. FB2's arms and rules are unchanged: every key the run
decodes is computed by the lines of FB2's episode loop (`../qshift_fb2/fb2_run.py`, episode_job), copied below in
order and marked "# FB2". What differs is only where each line runs:

  plan       per block: det (detector_only), lab (calibration) and, from block WINDOW on, eval (evaluation), with
             FB2's row counts and FB3's seed keys (`fb3:<schedule>:e<e>:b<tt>:<part>`).
  sampler    the broker's: FB2's D.sample at the block's true state (episode parameters from FB3_PARAMS.json),
             returned as booleans. Detector-only partitions return no labels.
  step       the controller, in its own process (step_child.py). At block t it sees the detector rows and calibration
             labels of blocks before t only (lags 1 and 1), never the episode's truth, and returns the controller arms'
             keys. FB2's lines for arms FB3 does not decode (LA, LA2, LA_R*, CB, the fixed bank arms) are left out;
             no decoded arm depends on them. AD2's estimate gets truth_sup=None: in FB2 the truth feeds only the
             correctness diagnostics `true_class` and `learned_correct` (ad1.estimate_window, brt.learn), never a key.
  reference  ORACLE's key, "bank:" + the true state, from the episode parameters. Called by the runner, not by the
             controller.
  decode     one arm's prediction for an evaluation partition: the key's model, re1's decoders, FB2's predict
             ("l2"; A_nominal: "plain" at the nominal model), as booleans.
  preflight  every fixed key's decoders build.
  admit      the FB3 analysis (fb3_analyze.py) on the scored partitions, after the reconstruction check.
"""
from __future__ import annotations

import json
from collections import OrderedDict

import numpy as np

import fb3_config as C  # noqa: I001  (FB2's configuration chain: DB8 .. DB1, AD2/AD3 on sys.path)

PARAMS_FILE = "FB3_PARAMS_A2.json"       # attempt 2 (FB3_PARAMS.json: attempt 1, stopped before any draw)
PARTS = (("det", "detector_only"), ("lab", "calibration"), ("eval", "evaluation"))
ROWS = {"det": C.DET_PER_BLOCK, "lab": C.LAB_PER_BLOCK, "eval": C.EVAL_PER_BLOCK}
SRC_ARMS = ("W0F", "ID", "IDK3", "IDK2", "IDK", "AD3")


def _job(job):
    s, e = job.rsplit("_e", 1)
    return s, int(e)


def _params():
    return json.loads((C.ROOT / PARAMS_FILE).read_text(encoding="utf-8"))["params"]


def truth_of(prm, s):
    return lambda t: C.block_state(s, t, prm)


# ------------------------------------------------------------------ the frozen book and plan
def episodes():
    return dict(C.EPISODES)


def seed_keys(eps):
    return [C.block_key(s, e, t, p) for s in eps for e in range(eps[s]) for t in range(C.BLOCKS) for p, _ in PARTS
            if p != "eval" or t >= C.WINDOW]


_COLS = []


def n_detectors():
    if not _COLS:
        from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
        _COLS.append(int(m.build_base_circuit(C.spec(gate_p=C.P0, measurement_p=C.P0)).num_detectors))
    return _COLS[0]


def plan(ctx, job):
    s, e = _job(job)
    cols = n_detectors()
    return [{"key": f"b{t:02d}:{p}", "block": t, "role": r, "rows": ROWS[p], "cols": cols,
             "seed_key": C.block_key(s, e, t, p)}
            for t in range(C.BLOCKS) for p, r in PARTS if p != "eval" or t >= C.WINDOW]


# ------------------------------------------------------------------ the broker's sampler and the runner's reference arm
def sample_state(state, rows, seed):
    import db_core as D
    x, y = D.sample(state, rows, seed)
    return np.asarray(x, bool), np.asarray(y, bool)


def sampler_from(prm_of):
    def sampler(ctx, job, e):
        s, _ = _job(job)
        x, y = sample_state(truth_of(prm_of(job), s)(e["block"]), e["rows"], e["seed"])
        return x if e["role"] == "detector_only" else (x, y)
    return sampler


def sampler(ctx, job, e):
    return sampler_from(lambda j: _params()[j])(ctx, job, e)


def reference_from(prm_of):
    def reference(ctx, job, t):
        s, _ = _job(job)
        return {"ORACLE": "bank:" + truth_of(prm_of(job), s)(t)} if t >= C.WINDOW else {}
    return reference


def reference(ctx, job, t):
    return reference_from(lambda j: _params()[j])(ctx, job, t)


# ------------------------------------------------------------------ the controller (FB2's loop lines, blind to truth)
FIELDS = {"g_prev": ["num", -1.0, 1.0e12], "alarm": ["bool"], "alarm_block": ["num", -1, C.BLOCKS - 1],
          "seg0": ["num", 0, C.BLOCKS - 1], "L": ["num", 0, C.BLOCKS], "ident": ["str"], "diag": ["str"],
          **{f"src_{a}": ["str"] for a in SRC_ARMS}}
REPLAY = {"lags": {"detector_only": 1, "calibration": 1}, "fields": FIELDS}


class Controller:
    """FB2's episode_job state, minus everything that needs the truth or a decoder."""

    def __init__(self):
        import db2_core as G
        import fb2_core as FC
        import mm_contract as K
        tr = json.loads((C.DB1 / "TRAINING.json").read_text(encoding="utf-8"))
        self.tpl = {k: np.array(v) for k, v in tr["templates"].items()}
        self.tau_fit, self.risk, self.static = tr["tau_fit"], tr["risk"], tr["static_key"]
        self.classes = K.B.load_classes()
        self.dets, self.labx, self.laby, self.cnt = [], [], [], []
        self.seg0, self.changes, self.gs, self.library = 0, [], {}, {}
        self.prev = {a: "bank:" + self.static for a in C.BANK_ARMS}
        self.ident = FC.Ident()
        self.fb = FC.Episode(self.ident, C.CLASSES)
        self.idarms = {a: FC.IdArm(**v) for a, v in C.ID_ARMS.items()}
        self.w0f_hist, self.fb_a = {}, None
        self.trk = G.Tracker()
        self.n_alarms_seen = 0
        self.n_log = 0

    def observe(self, t, view):
        """Block t-1's detector rows and calibration partition (lag 1), as FB2 appended them at its iteration t-1."""
        import ad3
        u = t - 1
        x = np.asarray(view.detectors(f"b{u:02d}:det"), np.uint8)
        self.dets.append(x)
        self.cnt.append(ad3.counts(x))
        self.labx.append(np.asarray(view.detectors(f"b{u:02d}:lab"), np.uint8))
        self.laby.append(np.asarray(view.labels(f"b{u:02d}:lab"), np.uint8))

    def change_test(self, t):
        import ad3
        u = t - 1                                                    # FB2
        k0, n0 = ad3.pool(self.cnt[ad3.segment_lo(self.seg0, u):u])  # FB2
        self.gs[u] = ad3.g_stat(*self.cnt[u], k0, n0)                # FB2
        if self.gs[u] > C.AD3_TAU:                                    # FB2
            self.seg0 = u                                             # FB2
            self.changes.append(u)                                    # FB2

    def decide(self, t):
        """FB2's lines for block t's keys (t >= WINDOW). -> (keys, sources, diagnostics)."""
        import ad2
        import ad3
        import db2_core as G
        import db4_core as F
        import db_core as D
        from db8_run import _bank_arm
        cnt, dets, labx, laby, seg0 = self.cnt, self.dets, self.labx, self.laby, self.seg0
        classes, tpl, tau_fit, risk, static = self.classes, self.tpl, self.tau_fit, self.risk, self.static
        truth_sup = None                                              # FB3: the controller never sees the truth
        t_idx, t_flip = ad3._truth(classes, truth_sup)               # FB2 (diagnostics only: (None, None))
        w0 = t - C.WINDOW                                             # FB2
        model, sup, est = ad2.estimate(dets[w0:t], labx[w0:t], laby[w0:t], classes, truth_sup)   # FB2
        k_ad = ad2.model_key(est, sup)                                # FB2
        seg_len = t - seg0                                            # FB2
        src, k3, e3, store = None, None, None, None                   # FB2
        if seg_len >= C.WINDOW:                                       # FB2
            src, k3, e3 = "window", k_ad, dict(est)                   # FB2
            if not est["flagged"]:                                    # FB2
                store = (k_ad, model, sup, est, ad3.pool(cnt[w0:t]))  # FB2
        else:                                                         # FB2
            kk, nn = ad3.pool(cnt[seg0:t])                            # FB2
            hit = ad3.recall(self.library, kk, nn, C.AD3_TAU)         # FB2
            if hit is not None:                                       # FB2
                ent = self.library[hit[1]]                            # FB2
                ci, fl = ent["est"]["class_index"], ent["est"]["flip"]   # FB2
                src, k3 = "recall", ent["key"]                        # FB2
                e3 = {"flagged": False, "class_index": ci, "flip": fl, "true_class": t_idx,
                      "learned_correct": bool(t_idx is not None and ci == t_idx and fl == t_flip),
                      "p_hat": ent["est"]["p_hat"], "b_hat": ent["est"]["b_hat"], "recall_g": hit[0]}   # FB2
            if src is None:                                           # FB2
                src, k3, e3 = "ad_fallback", k_ad, dict(est)          # FB2
        if store is not None:                                         # FB2
            kx, mx, sx, ex, (kc, nc) = store                          # FB2
            self.library[ad3._ident(ex)] = {"key": kx, "model": mx, "sup": sx, "est": ex, "k": kc, "n": nc}   # FB2
        e3.update({"source": src, "seg0": seg0, "seg_len": seg_len})  # FB2
        lo = ad3.segment_lo(seg0, t)                                  # FB2
        L = t - lo                                                    # FB2
        kseg, nseg = ad3.pool(cnt[lo:t])                              # FB2
        gf = {st: D.g_fit(kseg, nseg, tpl[st]) for st in C.STATES}    # FB2
        name = lambda k: k.split(":", 1)[1] if k.startswith("bank:") else None   # noqa: E731  FB2
        prev = self.prev
        kb, P = D.bank_decide(gf, L, tau_fit, risk, name(prev["BANK"]))   # FB2
        alarm = len(self.changes) > self.n_alarms_seen                # FB2
        self.n_alarms_seen = len(self.changes)                        # FB2
        self.trk.observe(P, alarm)                                    # FB2
        snap = self.trk.snapshot()                                    # FB2
        kn_arm = {"BANK": kb}                                         # FB2
        for arm, (gm, kap) in C.CANDIDATES.items():                   # FB2
            kn_arm[arm] = G.gate(P, risk, self.trk, name(prev[arm]), gm, kap)   # FB2
        self.trk.commit(P)                                            # FB2
        keys, srcs = {}, {}                                           # FB2
        for arm, kn in kn_arm.items():                                # FB2
            keys[arm], srcs[arm] = F.fallback_key(kn, est, k_ad, prev[arm], static) if arm in C.FALLBACK_ARMS \
                else _bank_arm(kn, est, k_ad, prev[arm])              # FB2
        prev.update(keys)                                             # FB2
        self.w0f_hist[t] = keys["W0F"]                                # FB2 (FB1)
        if alarm:                                                     # FB2 (FB1)
            self.fb.at_alarm(t, cnt, self.w0f_hist.get(t - 2, "bank:" + static))   # FB2 (FB1)
            self.fb_a = t                                             # FB2 (FB1)
        fb, fb_a = self.fb, self.fb_a
        for arm, ia in self.idarms.items():                           # FB2 (FB1)
            keys[arm], srcs[arm] = ia.step(t, alarm, keys["W0F"], lambda n_blocks: fb.decision(fb_a, dets, n_blocks))   # FB2
        keys.update({"AD3": k3, "STATIC": "bank:" + static, "A_nominal": C.PLAIN_NOMINAL})   # FB2's arm_key, minus ORACLE
        srcs["AD3"] = src
        diag = {"estimate": est, "estimate_ad3": ad2._jsonable(e3), "gfit": {k: round(v, 3) for k, v in gf.items()},
                "plausible": P, "tracker": snap}
        return keys, srcs, alarm, L, diag


def step(ctx, job, t, state, view):
    """The frozen step: state is this episode's Controller (it lives in the step process)."""
    import ad2
    c = Controller() if state is None else state
    if t >= 1:
        c.observe(t, view)
    if t >= 2:
        c.change_test(t)
    out = {"g_prev": float(c.gs.get(t - 1, -1.0)), "alarm": False, "alarm_block": -1, "seg0": int(c.seg0), "L": 0,
           "ident": "", "diag": "", **{f"src_{a}": "" for a in SRC_ARMS}}
    if t < C.WINDOW:
        return c, {}, out
    keys, srcs, alarm, L, diag = c.decide(t)
    new = c.fb.log[c.n_log:]
    c.n_log = len(c.fb.log)
    out.update({"alarm": bool(alarm), "alarm_block": -1 if c.fb_a is None else int(c.fb_a), "L": int(L),
                "ident": json.dumps(ad2._jsonable(new), sort_keys=True) if new else "",
                "diag": json.dumps(ad2._jsonable(diag), sort_keys=True),
                **{f"src_{a}": str(srcs[a]) for a in SRC_ARMS}})
    if t == C.BLOCKS - 1:
        c.ident.close()
    return c, {a: keys[a] for a in C.CONTROLLER_ARMS}, out


# ------------------------------------------------------------------ decoders
_DEC = OrderedDict()
_CACHE = 48


def model_of(key):
    """A decoded key's (model, support), as FB2's `models` dict held it."""
    import ad2
    import brt
    p0 = C.spec(gate_p=C.P0, measurement_p=C.P0)
    if key == ad2.NOMKEY:
        return C.spec(**C.NOMINAL), None
    if key.startswith("bank:"):
        return p0, C.support(key[5:])
    if key.startswith("class:"):
        return p0, tuple(C.CLASSES[int(key[6:])]["support"])
    k = json.loads(key)
    if not (isinstance(k, list) and len(k) == 4 and k[0] == "est"):
        raise ValueError(f"unknown key {key!r}")
    return brt.zspec(k[1], k[2]), (tuple(k[3]) if k[3] is not None else None)


def _decoder(key):
    if key not in _DEC:
        if key == C.PLAIN_NOMINAL:
            from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m
            _DEC[key] = m.build_matching(m.build_decomposed_dem(m.build_base_circuit(C.spec(**C.NOMINAL))))
        else:
            import re1
            _DEC[key] = re1.decoders(*model_of(key))[0]
        while len(_DEC) > _CACHE:
            _DEC.popitem(last=False)
    _DEC.move_to_end(key)
    return _DEC[key]


def decode(ctx, key, det):
    import re1
    x = np.asarray(det, np.uint8)
    kind = "plain" if key == C.PLAIN_NOMINAL else "l2"
    return np.asarray(re1.predict(_decoder(key), x, kind), bool).reshape(-1)


IDENTITY_FILE = "FB3_IDENTITY.json"


def key_identity(key):
    """P1-11: what a fixed key's decoder is built on, as _decoder (re1.decoders' first decoder) builds it, without
    sampling: SHA-256 of the circuit's and of the detector error model's text, and the backend with its settings.
    The code and the installed versions behind them are pinned by the freeze's files and dists."""
    import hashlib

    import learner_d5 as LD
    import re1
    from outputs.qshift_correlated_decoder_v1_4 import model_v14 as m

    def h(o):
        return hashlib.sha256(str(o).encode()).hexdigest()
    if key == C.PLAIN_NOMINAL:
        c = m.build_base_circuit(C.spec(**C.NOMINAL))
        return {"circuit": h(c), "dem": h(m.build_decomposed_dem(c)), "backend": "model_v14.build_matching; predict plain"}
    model, sup = model_of(key)
    c = m.build_base_circuit(model) if sup is None else m.build_candidate_circuit(model, re1.R.L2_PRIOR, tuple(sup))
    return {"circuit": h(c), "dem": h(c.detector_error_model(decompose_errors=False, approximate_disjoint_errors=True)),
            "backend": "LdpcBPOSD " + json.dumps(LD.L2, sort_keys=True) + "; predict l2"}


def _identity():
    return json.loads((C.ROOT / IDENTITY_FILE).read_text(encoding="utf-8"))["keys"]


def preflight(keys):
    """Every fixed key's decoders build, and each key's identity equals the frozen FB3_IDENTITY.json (P1-11)."""
    out, ident = {}, _identity()
    for k in keys:
        try:
            _decoder(k)
            out[k] = "ok" if key_identity(k) == ident.get(k) else "identity differs from FB3_IDENTITY.json"
        except Exception as ex:  # noqa: BLE001  (any failure to build is reported)
            out[k] = f"decoders did not build: {type(ex).__name__}: {ex}"
    return out


def fixed_keys():
    """Every bank key a run can decode: each named state, FB3's class states and the static key's state."""
    return sorted({"bank:" + st for st in (*C.STATES, "E", *C.NEW_UNKNOWN, *C.FB1_STATES)} | {C.PLAIN_NOMINAL})


# ------------------------------------------------------------------ admission
def admit(b, records, scores):
    import fb3_analyze as A
    return A.admit(b, records, scores, _params())
