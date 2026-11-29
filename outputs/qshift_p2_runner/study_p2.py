"""P2 runner (Codex P1 review: P1-01, -02, -03, -05, -07, -08, -09, -10), on the P0 hotfix lifecycle. Derived from
study_p1.py (6372177c5), which is unchanged.

The runner drives every episode. The study supplies only frozen functions, named in the freeze as "module:function":
  plan(ctx, job)                 ordered partitions [{"key", "block", "role", "rows", "cols", "seed_key"}]. It names
                                 inventory keys; seeds come from the frozen book, never from the study.
  sampler(ctx, job, entry)       called only by the broker process: detector rows, plus labels for labelled roles.
  step(ctx, job, t, state, view) the controller for block t -> (state, {arm: key}, output). `view` holds only the
                                 partitions the freeze makes visible at t; evaluation partitions are never in it.
  decode(ctx, key, det)          one decoder's predictions for detector rows, by key.
  preflight(keys), seed_keys(episodes), episodes(), admit(binding, records, scores)
Per block t the runner draws the block's partitions in the frozen order (through the broker), calls `step`, and decodes
every evaluation partition of block t with each declared arm's chosen key. The study never draws, never sees an
evaluation label, and never sees a score: scores exist only at admission.

Before any draw (inside the guard, before the claim): every job's plan must use each seed of the book exactly once and
nothing else, with valid roles, rows, widths and block order; no seed of the book may be spent in this repository.
Admission (in the run, and again in `admit` under its own guard) requires the ledger, the registry, the trace schema,
an exact replay of every step on the archive with the same visibility, an exact replay of every prediction with the
frozen decoder and the recorded key, and the independent scorer (scorer2.py).

Freeze: {"schema", "code_head", "runtime", "files", "training", "seeds", "reserved_seeds", "episodes", "workers",
         "entry", "import_roots", "dists", "fixed_keys", "learned_key_rule", "limits", "arms", "replay"}
  replay: {"lags": {"detector_only": int, "calibration": int}, "fields": {name: ["num", lo, hi] | ["bool"] | ["str"]}}
  A partition of role r and block u is visible at step t when u <= t - lags[r].
Trust root as before: the approved freeze commit; hashes, not signatures."""
from __future__ import annotations

import importlib
import io
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

import envcheck as E  # noqa: I001
import ledger2 as L
import lifecycle11p0 as LC
import runkit as RK
from strict import check_inventory, jbytes, loads, need, same, sha

SCHEMA = "qshift-p2-freeze-1"
FIELDS = {"schema", "code_head", "runtime", "files", "training", "seeds", "reserved_seeds", "episodes", "workers",
          "entry", "import_roots", "dists", "fixed_keys", "learned_key_rule", "limits", "arms", "replay"}
ENTRY = {"plan", "sampler", "step", "decode", "preflight", "seed_keys", "episodes", "admit"}
LEARNED_KEY_RULES = {"stop_run"}
ROLES = ("detector_only", "calibration", "evaluation")
SEED_FIELDS = ("seeds", "rehearsal_seeds", "diag_seeds", "train_seeds", "screen_seeds")
norm = E.norm


def job_names(episodes):
    return [f"{s}_e{e}" for s, n in episodes.items() for e in range(n)]


def worker_check(context):
    bad = (E.interpreter_problems() + E.path_problems(context["repo"], context["import_roots"]) +
           E.stale_bytecode(context["repo"], context["files"]) +
           E.origin_problems(context["repo"], context["files"], context["dists"]))
    need(not bad, f"environment: {bad}")


def resolve(context, role):
    mod, _, fn = context["entry"][role].partition(":")
    need(mod and fn and fn.isidentifier(), f"entry {role}")
    m = importlib.import_module(mod)
    f = getattr(m, "__file__", None)
    need(f is not None, f"entry {role}: module has no file")
    p, repo = Path(f).resolve(), Path(context["repo"]).resolve()
    need(p.is_relative_to(repo), f"entry {role}: module is outside the repository")
    rel = p.relative_to(repo).as_posix()
    need(rel in context["files"] and norm(rel, p.read_bytes()) == context["files"][rel], f"entry {role}: module is not frozen")
    out = getattr(m, fn, None)
    need(callable(out), f"entry {role}: {fn} is not a function")
    return out


def frozen_json(context, role):
    rel = context[role]
    b = (Path(context["repo"]) / rel).read_bytes()
    need(norm(rel, b) == context["files"][rel], f"frozen input differs: {rel}")
    return loads(b)


# ------------------------------------------------------------------ the draw plan, checked against the book
def full_plan(ctx, job):
    """The job's frozen plan with each seed taken from the frozen book. Raises Invalid on any malformed entry."""
    book = frozen_json(ctx, "seeds")["seeds"]
    plan = resolve(ctx, "plan")(ctx, job)
    need(isinstance(plan, list) and plan, f"{job}: plan")
    keys, last, out = set(), -1, []
    for e in plan:
        need(isinstance(e, dict) and set(e) == {"key", "block", "role", "rows", "cols", "seed_key"}, f"{job}: plan entry")
        k = e["key"]
        need(type(k) is str and k and "/" not in k and k not in keys, f"{job}: plan key {k!r}")
        need(type(e["block"]) is int and e["block"] >= last, f"{job}: {k}: blocks out of order")
        need(e["role"] in ROLES, f"{job}: {k}: role")
        need(type(e["rows"]) is int and e["rows"] > 0 and type(e["cols"]) is int and e["cols"] > 0, f"{job}: {k}: rows, cols")
        need(e["seed_key"] in book, f"{job}: {k}: seed key {e['seed_key']!r} is not in the book")
        keys.add(k)
        last = e["block"]
        out.append({**e, "seed": book[e["seed_key"]]})
    return out


def check_plans(ctx, jobs):
    """Every seed of the book is used exactly once, by exactly one planned partition."""
    book = frozen_json(ctx, "seeds")["seeds"]
    plans = {j: full_plan(ctx, j) for j in jobs}
    used = [e["seed_key"] for p in plans.values() for e in p]
    need(len(used) == len(set(used)), "plan: a seed key is planned twice")
    need(set(used) == set(book), f"plan: book keys not planned: {sorted(set(book) - set(used))[:3]}")
    return plans


# ------------------------------------------------------------------ what a step may see
class View:
    """Partitions visible at block t: role r, block u with u <= t - lags[r]. Evaluation partitions are never stored."""

    def __init__(self, store, t, lags):
        self._s, self.t, self._lags = store, t, lags

    def _get(self, key):
        need(key in self._s, f"step {self.t}: {key} is not available to the controller")
        u, role, det, lab = self._s[key]
        need(u <= self.t - self._lags[role], f"step {self.t}: {key} (block {u}, {role}) is not visible yet")
        return role, det, lab

    def keys(self):
        return sorted(k for k, (u, r, _, _) in self._s.items() if u <= self.t - self._lags[r])

    def detectors(self, key):
        return self._get(key)[1].copy()

    def counts(self, key):
        d = self._get(key)[1]
        return d.sum(axis=0, dtype=np.int64), int(len(d))

    def labels(self, key):
        role, _, lab = self._get(key)
        need(role == "calibration", f"step {self.t}: {key} has no labels for the controller")
        return lab.copy()


def _plain(v):
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


def check_item(item, spec, arms, has_eval):
    """One block's trace: exactly the frozen fields with their types and bounds, and one key per arm on scored blocks."""
    t = item["block"]
    out, act = item["output"], item["actions"]
    need(isinstance(out, dict) and set(out) == set(spec["fields"]),
         f"trace b{t}: fields {sorted(out) if isinstance(out, dict) else out!r} differ from the frozen ones")
    for f, rule in spec["fields"].items():
        v = out[f]
        if rule[0] == "num":
            need(type(v) in (int, float) and math.isfinite(v), f"trace b{t}.{f}: not a finite number")
            need(rule[1] <= v <= rule[2], f"trace b{t}.{f} = {v} is outside its bounds [{rule[1]}, {rule[2]}]")
        elif rule[0] == "bool":
            need(type(v) is bool, f"trace b{t}.{f}: not a boolean")
        else:
            need(type(v) is str, f"trace b{t}.{f}: not a string")
    need(isinstance(act, dict) and set(act) == (set(arms) if has_eval else set()) and
         all(type(k) is str and k for k in act.values()), f"trace b{t}: actions {sorted(act) if isinstance(act, dict) else act!r}")


def check_replay_spec(spec):
    need(isinstance(spec, dict) and set(spec) == {"lags", "fields"}, "replay: fields")
    need(isinstance(spec["lags"], dict) and set(spec["lags"]) == {"detector_only", "calibration"} and
         all(type(v) is int and v >= 0 for v in spec["lags"].values()), "replay: lags")
    need(isinstance(spec["fields"], dict) and spec["fields"], "replay: no fields")
    for f, r in spec["fields"].items():
        need(type(f) is str and isinstance(r, list) and r and (
            (r[0] == "num" and len(r) == 3 and all(type(x) in (int, float) and math.isfinite(x) for x in r[1:]) and r[1] <= r[2])
            or (r[0] in ("bool", "str") and len(r) == 1)), f"replay: field {f!r}")


def _lags(spec):
    return {**spec["lags"], "evaluation": 0}


def run_steps(ctx, job, plan, step_fn, decode_fn, get_rows, emit):
    """The episode loop, shared by the run and the replay. get_rows(entry) -> (det, lab or None) for each planned
    partition in order; emit(key, arm, pred) receives every prediction. -> trace items."""
    spec, arms = ctx["replay"], ctx["arms"]
    store, state, trace = {}, None, []
    blocks = sorted({e["block"] for e in plan})
    for t in blocks:
        evals = []
        for e in (e for e in plan if e["block"] == t):
            det, lab = get_rows(e)
            if e["role"] == "evaluation":
                evals.append((e["key"], det))
            else:
                store[e["key"]] = (t, e["role"], det, lab)
        state, actions, out = step_fn(ctx, job, t, state, View(store, t, _lags(spec)))
        item = {"block": t, "actions": _plain(actions), "output": _plain(out)}
        check_item(item, spec, arms, bool(evals))
        trace.append(item)
        for k, det in evals:
            for arm in arms:
                pred = decode_fn(ctx, item["actions"][arm], det)
                need(isinstance(pred, np.ndarray) and pred.dtype == np.bool_ and pred.shape == (len(det),),
                     f"{job}: {k}/{arm}: decoder output shape")
                emit(k, arm, pred)
    return trace


# ------------------------------------------------------------------ the freeze
class Study:
    def __init__(self, repo, freeze_rel):
        self.repo, self.rel = Path(repo).resolve(), freeze_rel

    def git(self, *args):
        p = subprocess.run(["git", "--no-replace-objects", "-C", str(self.repo), *args], capture_output=True)
        need(p.returncode == 0, f"git {args[0]} failed")
        return p.stdout

    def blobs(self, head, rels):
        rels = list(rels)
        need(all("\n" not in r for r in rels), "path")
        p = subprocess.run(["git", "--no-replace-objects", "-C", str(self.repo), "cat-file", "--batch"],
                           input="".join(f"{head}:{r}\n" for r in rels).encode(), capture_output=True)
        need(p.returncode == 0, "git cat-file failed")
        f, out = io.BytesIO(p.stdout), {}
        for r in rels:
            h = f.readline().split()
            need(len(h) == 3 and h[1] == b"blob", f"frozen file missing at HEAD: {r}")
            out[r] = f.read(int(h[2]))
            need(f.read(1) == b"\n", "git cat-file output")
        need(not f.read(1), "git cat-file output")
        return out

    def verify(self, approved_head=None):
        head = self.git("rev-parse", "HEAD").decode().strip()
        need(approved_head is None or approved_head == head, "HEAD is not the approved revision")
        raw = self.git("cat-file", "blob", f"{head}:{self.rel}")
        fz = loads(raw)
        need(isinstance(fz, dict) and set(fz) == FIELDS and fz["schema"] == SCHEMA, "freeze fields")
        need(norm(self.rel, (self.repo / self.rel).read_bytes()) == norm(self.rel, raw), "working freeze differs from HEAD")
        need(self.git("rev-list", "--parents", "-n", "1", head).decode().split() == [head, fz["code_head"]],
             "freeze commit is not directly above its code commit")
        need(self.git("diff", "--name-only", fz["code_head"], head).decode().split("\n") == [self.rel, ""],
             "freeze commit changes other files")
        need(not self.git("status", "--porcelain", "--untracked-files=no").strip(), "tracked files are modified")
        bad = RK.check_runtime(fz["runtime"])
        need(not bad, f"runtime differs from the freeze: {bad}")
        need(isinstance(fz["entry"], dict) and set(fz["entry"]) == ENTRY and all(type(v) is str for v in fz["entry"].values()),
             "entry points")
        need(isinstance(fz["import_roots"], list) and fz["import_roots"] and
             all(type(r) is str and ".." not in Path(r).parts and not Path(r).is_absolute() for r in fz["import_roots"]),
             "import roots")
        need(isinstance(fz["dists"], dict) and all(type(v) is str for v in fz["dists"].values()), "distributions")
        need(isinstance(fz["fixed_keys"], list) and fz["fixed_keys"] and all(type(k) is str for k in fz["fixed_keys"]) and
             len(set(fz["fixed_keys"])) == len(fz["fixed_keys"]), "fixed keys")
        need(fz["learned_key_rule"] in LEARNED_KEY_RULES, "learned-key rule")
        need(isinstance(fz["arms"], list) and fz["arms"] and all(type(a) is str and a and "/" not in a for a in fz["arms"])
             and len(set(fz["arms"])) == len(fz["arms"]), "arms")
        import guarded2 as GD
        GD.check_limits(fz["limits"])
        check_replay_spec(fz["replay"])
        files, data = fz["files"], {}
        need(isinstance(files, dict) and files and {fz["training"], fz["seeds"], *fz["reserved_seeds"]} <= set(files),
             "inputs are not in the freeze")
        committed = self.blobs(head, files)
        for rel, h in files.items():
            need(".." not in Path(rel).parts and not Path(rel).is_absolute(), f"path {rel}")
            p = self.repo / rel
            need(p.is_file(), f"frozen file missing: {rel}")
            data[rel] = p.read_bytes()
            need(norm(rel, data[rel]) == h == norm(rel, committed[rel]), f"frozen file differs: {rel}")
        ctx = {"repo": str(self.repo), "files": files, "import_roots": fz["import_roots"], "dists": fz["dists"],
               "entry": fz["entry"], "training": fz["training"], "seeds": fz["seeds"], "freeze_rel": self.rel,
               "arms": fz["arms"], "replay": fz["replay"]}
        worker_check(ctx)
        episodes = resolve(ctx, "episodes")()
        need(fz["episodes"] == episodes and list(fz["episodes"]) == sorted(episodes), "episodes")
        need(type(fz["workers"]) is int, "workers")
        book = loads(data[fz["seeds"]])
        seeds, reserved = book["seeds"], set()
        need(sorted(fz["reserved_seeds"]) == sorted(book["screened"]), "reserved seed files differ from the screened ones")
        for rel in fz["reserved_seeds"]:
            old = loads(data[rel])
            vals = {v for f in SEED_FIELDS for v in old.get(f, {}).values()}
            need(len(vals) == book["screened"][rel]["values"], f"{rel}: seed count")
            reserved |= vals
        check_inventory(seeds, resolve(ctx, "seed_keys")(episodes), reserved)
        plans = check_plans(ctx, job_names(episodes))
        worker_check(ctx)
        ident = {"head": head, "freeze_sha256": sha(raw), "runtime": RK.runtime_identity(),
                 "training_sha256": files[fz["training"]], "seeds_sha256": files[fz["seeds"]]}
        return Binding(ident, fz, seeds, ctx, plans)


class Binding:
    def __init__(self, identity, freeze, seeds, context, plans):
        self.identity, self.freeze, self.seeds, self.context, self.plans = identity, freeze, seeds, context, plans

    @property
    def jobs(self):
        return job_names(self.freeze["episodes"])


def preflight(b):
    keys = b.freeze["fixed_keys"]
    rep = resolve(b.context, "preflight")(list(keys))
    if not isinstance(rep, dict) or set(rep) != set(keys):
        return [f"preflight reported keys {sorted(rep) if isinstance(rep, dict) else type(rep).__name__}, not the fixed keys"]
    return [f"{k}: {v}" for k, v in sorted(rep.items()) if v != "ok"]


# ------------------------------------------------------------------ the episode, in a worker
def _job(ep, name):
    import broker as BR
    ctx = ep.context
    worker_check(ctx)
    plan = full_plan(ctx, name)
    step_fn, decode_fn = resolve(ctx, "step"), resolve(ctx, "decode")
    cl = BR.Client(ctx, ep.run_id, name)
    try:
        worker_check(ctx)
        ep.sampling_intent()

        def rows(e):
            got = cl.draw(e["key"])
            return got[0], (got[1] if e["role"] == "calibration" else None)
        trace = run_steps(ctx, name, plan, step_fn, decode_fn, rows, cl.predict)
        raw, meta, seeds = cl.finish()
    finally:
        cl.close()
    ep.sampling_confirmed(seeds)
    ep.commit({"job": name, "seeds": seeds, "evidence": meta, "trace": trace}, raw)


# ------------------------------------------------------------------ admission
def replay_episode(b, name, rec, raw, members):
    """The steps and the predictions, recomputed from the archive. Raises Invalid on any difference."""
    plan = b.plans[name]

    def rows(e):
        k, r = e["key"], e["role"]
        part = {"detector_only": "detector_only", "calibration": "calibration_det", "evaluation": "evaluation_det"}[r]
        det = np.unpackbits(members[f"{part}/{k}"], axis=-1, count=e["cols"]).astype(bool)
        lab = np.unpackbits(members[f"calibration_lab/{k}"], count=e["rows"]).astype(bool) if r == "calibration" else None
        return det, lab
    preds = {}
    trace = run_steps(b.context, name, plan, resolve(b.context, "step"), resolve(b.context, "decode"), rows,
                      lambda k, a, p: preds.__setitem__(f"prediction/{k}/{a}", np.packbits(p)))
    want = rec["trace"]
    if not same(loads(jbytes(trace)), want):
        i = next((i for i, (x, y) in enumerate(zip(loads(jbytes(trace)), want)) if not same(x, y)), min(len(trace), len(want)))
        need(False, f"{name}: replay differs from the record at block item {i}")
    for m, p in preds.items():
        need(np.array_equal(members[m], p), f"{name}: {m} differs from the frozen decoder on the recorded key and rows")


def check_study(b, body, episodes, ledger_d):
    """-> (study output, scores). Raises Invalid unless every check holds."""
    import scorer2 as SC
    need(body["identity"] == b.identity, "the run belongs to another revision, freeze, runtime or input set")
    need(body["jobs"] == b.jobs and body["workers"] == b.freeze["workers"], "the run's jobs or workers differ from the freeze")
    calls = L.check(ledger_d, body["run_id"], b.plans)
    scores = {}
    for nm in b.jobs:
        rec, raw = loads(episodes[nm][0]), episodes[nm][1]
        plan = b.plans[nm]
        need(set(rec) == {"job", "seeds", "evidence", "trace", "run_id", "archive_sha256"} and rec["job"] == nm,
             f"{nm}: record fields")
        need(rec["seeds"] == {e["key"]: e["seed"] for e in plan}, f"{nm}: record seeds differ from the frozen plan")
        ev = rec["evidence"]
        need(ev["roles"] == {e["key"]: e["role"] for e in plan} and ev["rows"] == {e["key"]: e["rows"] for e in plan}
             and ev["arms"] == sorted(b.freeze["arms"]), f"{nm}: record's evidence differs from the frozen plan")
        try:
            scores[nm] = SC.score_episode(rec, raw, ledger_d, nm, calls[nm], {e["key"]: e["cols"] for e in plan})
            members = SC._members(raw)
        except (SC.Mismatch, KeyError, ValueError) as ex:
            need(False, f"{nm}: independent scorer: {ex}")
        replay_episode(b, nm, rec, raw, members)
    return resolve(b.context, "admit")(b, {nm: loads(episodes[nm][0]) for nm in b.jobs}, scores), scores


# ------------------------------------------------------------------ the phases
def guard_rec(d):
    return Path(d) / "guard"


def launch(repo, freeze_rel, run_dir, approved_head, *, stall_timeout=20_000):
    """Inside the guard: verify -> guard identity -> preflight -> claim -> reserve -> execute -> bind."""
    import guarded2 as GD
    need(type(approved_head) is str, "an approved revision is required to launch")
    study = Study(repo, freeze_rel)
    b = study.verify(approved_head)
    d = L.ledger_dir(study.repo, b.identity["seeds_sha256"])
    GD.inside_guard(guard_rec(d), b.freeze["limits"])
    bad = preflight(b)
    need(bad == [], f"preflight: {bad}")
    resolve(b.context, "admit")
    need(not Path(run_dir).exists(), f"{Path(run_dir).name} already exists")
    L.claim(d, {"head": b.identity["head"], "freeze_sha256": b.identity["freeze_sha256"], "claimed": LC.now()},
            [v for v in b.seeds.values()])

    def again():
        need(study.verify().identity == b.identity, "the study changed during the run")
    res = LC.reserve(run_dir, b.identity, b.jobs, b.freeze["workers"])
    L.bind(d, res.body["run_id"])
    ctx = {**b.context, "ledger": str(d)}
    close = LC.execute(res, [(n, n) for n in b.jobs], _job, context=ctx, stall_timeout=stall_timeout,
                       commit_hook=(__name__, "worker_check"), final_check=again,
                       admission=lambda body, episodes, used: check_study(b, body, episodes, d))
    close_sha = LC.load_success(run_dir)[3] if close["outcome"] == "succeeded" else None
    GD.bind(guard_rec(d), {"run_id": res.body["run_id"], "outcome": close["outcome"], "close_sha256": close_sha})
    return close


def _outer(repo, freeze_rel):
    """What the outer commands read: the committed freeze only. No study code is imported or run."""
    study = Study(repo, freeze_rel)
    head = study.git("rev-parse", "HEAD").decode().strip()
    fz = loads(study.git("cat-file", "blob", f"{head}:{freeze_rel}"))
    need(isinstance(fz, dict) and fz.get("schema") == SCHEMA and isinstance(fz.get("files"), dict), "freeze fields")
    import guarded2 as GD
    GD.check_limits(fz.get("limits"))
    d = L.ledger_dir(study.repo, fz["files"][fz["seeds"]])
    me = Path(__file__).resolve().with_name("launch_p2.py")
    need(me.is_relative_to(study.repo) and me.relative_to(study.repo).as_posix() in fz["files"], "launcher is not frozen")
    return study, head, fz, d, me


def _watch(d):
    return [Path(d) / s for s in ("seeds", "labels", "predictions")] + [L.spent_dir(d)]


def run_guarded(repo, freeze_rel, run_dir, approved_head):
    """The only start of a study. -> the guard's record."""
    import guarded2 as GD
    study, head, fz, d, me = _outer(repo, freeze_rel)
    need(head == approved_head, "HEAD is not the approved revision")
    need(not Path(run_dir).exists(), f"{Path(run_dir).name} already exists")
    need(not (d / "ATTEMPT.json").exists() and not guard_rec(d).exists(), "this seed inventory was already launched")
    argv = [sys.executable, "-B", "-E", "-s", str(me), "launch", freeze_rel, str(Path(run_dir).resolve()), approved_head]
    return GD.run(argv, guard_rec(d), run_dir, fz["limits"], _watch(d))


def admit_guarded(repo, freeze_rel, run_dir, out):
    """Admission under its own guard. -> the admission's output, only from a clean, bound guarded admission."""
    import guarded2 as GD
    study, head, fz, d, me = _outer(repo, freeze_rel)
    base = d / "admit"
    base.mkdir(parents=True, exist_ok=True)
    rec = base / str(len(list(base.iterdir())) + 1)
    argv = [sys.executable, "-B", "-E", "-s", str(me), "admit-inner", freeze_rel, str(Path(run_dir).resolve()), str(out),
            str(rec)]
    GD.run(argv, rec, run_dir, fz["limits"], _watch(d))
    g = GD.accepted(rec, fz["limits"])
    raw = Path(out).read_bytes()
    need(g["bound"] == {"run_id": loads(raw)["run_id"], "output_sha256": sha(raw)}, "admission: the output is not the bound one")
    return loads(raw)


def admit_inner(repo, freeze_rel, run_dir, out, rec):
    import guarded2 as GD
    study = Study(repo, freeze_rel)
    b = study.verify()
    d = L.ledger_dir(study.repo, b.identity["seeds_sha256"])
    need(Path(rec).resolve().parent == (d / "admit").resolve(), "admission record is not this attempt's")
    GD.inside_guard(rec, b.freeze["limits"])
    g = GD.accepted(guard_rec(d), b.freeze["limits"])
    body, episodes, _, close_sha = LC.load_success(run_dir)
    need(g["bound"] == {"run_id": body["run_id"], "outcome": "succeeded", "close_sha256": close_sha},
         "guard: the run's guard record is bound to another run or closing")
    result, scores = check_study(b, body, episodes, d)
    raw = jbytes({"run_id": body["run_id"], "close_sha256": close_sha, "result": result, "scores": scores,
                  "guard": {k: g[k] for k in ("seconds", "peak_job_memory", "peak_disk", "processes")}, **b.identity})
    L.write_new(Path(out), raw)
    GD.bind(rec, {"run_id": body["run_id"], "output_sha256": sha(raw)})


def make_freeze(repo, code_head, files, *, training, seeds, reserved_seeds, episodes, workers, entry, import_roots,
                fixed_keys, limits, arms, replay, learned_key_rule="stop_run", imports=()):
    repo = Path(repo).resolve()
    for m in imports:
        importlib.import_module(m)
    blobs = Study(repo, "").blobs(code_head, files)
    return jbytes({"schema": SCHEMA, "code_head": code_head, "runtime": RK.runtime_identity(),
                   "files": {r: norm(r, blobs[r]) for r in sorted(files)}, "training": training, "seeds": seeds,
                   "reserved_seeds": sorted(reserved_seeds), "episodes": episodes, "workers": workers, "entry": entry,
                   "import_roots": import_roots, "dists": E.loaded_dists(repo), "fixed_keys": fixed_keys,
                   "learned_key_rule": learned_key_rule, "limits": limits, "arms": arms, "replay": replay})
