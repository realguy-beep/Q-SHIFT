"""P1 (Codex v11 review NEW-3): a launcher with fixed entry points, on the P0 hotfix's lifecycle. Derived from study11p0.py.

What changes from study11p0
  - No callables are accepted. `launch(repo, freeze_rel, run_dir, approved_head)` takes paths and a revision only. The
    job, preflight, seed keys, episode list and admission are named in the freeze as "module:function" and resolved
    here, after verification, from frozen modules only. The pool is the lifecycle's own; none can be passed.
  - The interpreter must be fresh: -B -E -s, sys.path exactly the declared import roots plus the install's folders,
    and no cached bytecode beside any frozen source (envcheck.py).
  - Module origins are checked, not only repository modules: every loaded file outside the repository must be standard
    library or a file of a frozen distribution at its frozen version with its RECORD hash.
  - These checks run in the launcher before reservation, in every worker before its first draw (wrapped around
    `Episode.sampling_intent`), and again before every commit.
  - Preflight: the study's frozen preflight must build and exercise every declared fixed key and report exactly those
    keys, all "ok". The rule for learned keys that do not build is declared in the freeze; only "stop_run" is accepted,
    which is what the lifecycle does with any failed job.

Freeze: {"schema", "code_head", "runtime", "files", "training", "seeds", "reserved_seeds", "episodes", "workers",
         "entry", "import_roots", "dists", "fixed_keys", "learned_key_rule", "limits", "replay"}
  entry: {"job", "preflight", "seed_keys", "episodes", "plan", "admit", "replay"}: each "module:function"
Ledger (ledger.py): one attempt per seed inventory, claimed outside the run folder before reservation; every sampler
call journalled before it is made; admission checks the ledger against the study's frozen draw plan.
Guard (guarded.py, part 4): `run_guarded` is the only start; `launch` refuses unless it is the guard's child, in the
guard's job, under the freeze's limits; `admit` requires the guard's clean record.
Replay (replay.py, part 5): every record carries a decision trace; admission checks it against the frozen bounds and
requires the study's frozen replay, on the archived role-allowed rows, to reproduce it exactly.
Trust root and limits as study11p0: the freeze commit the owner approved; hashes, not signatures."""
from __future__ import annotations

import importlib
import io
import subprocess
import sys
from pathlib import Path

import envcheck as E  # noqa: I001
import guarded as GD
import ledger as L
import replay as RP
import lifecycle11p0 as LC
import runkit as RK
from strict import check_inventory, jbytes, loads, need, sha

SCHEMA = "qshift-p1-freeze-1"
FIELDS = {"schema", "code_head", "runtime", "files", "training", "seeds", "reserved_seeds", "episodes", "workers",
          "entry", "import_roots", "dists", "fixed_keys", "learned_key_rule", "limits", "replay"}
ENTRY = {"job", "preflight", "seed_keys", "episodes", "plan", "admit", "replay"}
LEARNED_KEY_RULES = {"stop_run"}
SEED_FIELDS = ("seeds", "rehearsal_seeds", "diag_seeds", "train_seeds", "screen_seeds")
norm = E.norm


def job_names(episodes):
    return [f"{s}_e{e}" for s, n in episodes.items() for e in range(n)]


def environment_problems(context):
    """Everything NEW-3 asks of the process, on its current state."""
    return (E.interpreter_problems() + E.path_problems(context["repo"], context["import_roots"]) +
            E.stale_bytecode(context["repo"], context["files"]) +
            E.origin_problems(context["repo"], context["files"], context["dists"]))


def worker_check(context):
    """Commit hook and pre-draw check. Raises Invalid on any problem."""
    bad = environment_problems(context)
    need(not bad, f"environment: {bad}")


def resolve(context, role):
    """The frozen entry point for `role`. Its module must be a frozen file with the frozen bytes."""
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
        """-> Binding. Re-reads everything; raises Invalid on any difference."""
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
        GD.check_limits(fz["limits"])
        RP.check_decisions(fz["replay"])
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
               "entry": fz["entry"], "training": fz["training"], "seeds": fz["seeds"]}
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
        worker_check(ctx)
        ident = {"head": head, "freeze_sha256": sha(raw), "runtime": RK.runtime_identity(),
                 "training_sha256": files[fz["training"]], "seeds_sha256": files[fz["seeds"]]}
        return Binding(ident, fz, seeds, loads(data[fz["training"]]), ctx)


class Binding:
    def __init__(self, identity, freeze, seeds, training, context):
        self.identity, self.freeze, self.seeds, self.training, self.context = identity, freeze, seeds, training, context

    @property
    def jobs(self):
        return job_names(self.freeze["episodes"])


def frozen_json(context, role):
    """Worker-side read of the frozen training or seed file, hash-checked on the bytes that are parsed."""
    rel = context[role]
    b = (Path(context["repo"]) / rel).read_bytes()
    need(norm(rel, b) == context["files"][rel], f"frozen input differs: {rel}")
    return loads(b)


def preflight(b):
    """The study's frozen preflight builds and exercises every fixed key. -> [] or the problems."""
    keys = b.freeze["fixed_keys"]
    rep = resolve(b.context, "preflight")(list(keys))
    if not isinstance(rep, dict) or set(rep) != set(keys):
        return [f"preflight reported keys {sorted(rep) if isinstance(rep, dict) else type(rep).__name__}, not the fixed keys"]
    return [f"{k}: {v}" for k, v in sorted(rep.items()) if v != "ok"]


def _job(ep, args):
    """The only job function the lifecycle is given. Resolves the study's frozen job in the worker and checks the
    process before the job's first draw. The commit hook checks it again before every commit."""
    ctx = ep.context
    worker_check(ctx)
    fn = resolve(ctx, "job")
    real = ep.sampling_intent

    def sampling_intent():
        worker_check(ctx)
        real()
    ep.sampling_intent = sampling_intent
    fn(ep, args)


def launch(repo, freeze_rel, run_dir, approved_head, *, stall_timeout=20_000):
    """verify -> environment -> preflight -> reserve -> execute. No callable is accepted."""
    need(type(approved_head) is str, "an approved revision is required to launch")
    study = Study(repo, freeze_rel)
    b = study.verify(approved_head)
    bad = preflight(b)
    need(bad == [], f"preflight: {bad}")
    admit_fn = resolve(b.context, "admit")
    need(not Path(run_dir).exists(), f"{Path(run_dir).name} already exists")
    d = L.ledger_dir(study.repo, b.identity["seeds_sha256"])
    GD.inside_guard(d, b.freeze["limits"])          # before the claim: an unguarded start spends nothing
    L.claim(d, {"head": b.identity["head"], "freeze_sha256": b.identity["freeze_sha256"], "run_folder": Path(run_dir).name,
                "claimed": LC.now()})

    def again():
        need(study.verify().identity == b.identity, "the study changed during the run")
    res = LC.reserve(run_dir, b.identity, b.jobs, b.freeze["workers"])
    L.bind(d, res.body["run_id"])
    ctx = {**b.context, "ledger": str(d)}
    return LC.execute(res, [(n, n) for n in b.jobs], _job, context=ctx, stall_timeout=stall_timeout,
                      commit_hook=(__name__, "worker_check"), final_check=again,
                      admission=lambda body, episodes, used: check_study(b, admit_fn, body, episodes, used, d))


def run_guarded(repo, freeze_rel, run_dir, approved_head):
    """The only start of a study: verify, then `launch_p1.py launch` as the guard's child under the frozen limits.
    -> the guard's record."""
    need(type(approved_head) is str, "an approved revision is required to launch")
    study = Study(repo, freeze_rel)
    b = study.verify(approved_head)
    bad = preflight(b)
    need(bad == [], f"preflight: {bad}")
    resolve(b.context, "admit")
    need(not Path(run_dir).exists(), f"{Path(run_dir).name} already exists")
    d = L.ledger_dir(study.repo, b.identity["seeds_sha256"])
    need(not (d / "ATTEMPT.json").exists() and not GD.record_dir(d).exists(),
         "this seed inventory was already launched")
    me = Path(__file__).resolve().with_name("launch_p1.py")
    need(me.is_relative_to(study.repo) and me.relative_to(study.repo).as_posix() in b.freeze["files"], "launcher is not frozen")
    argv = [sys.executable, "-B", "-E", "-s", str(me), "launch", freeze_rel, str(Path(run_dir).resolve()), approved_head]
    return GD.run(argv, d, run_dir, b.freeze["limits"])


def admit(repo, freeze_rel, run_dir):
    """-> (study's admitted pairs, provenance). The only way analysis obtains records."""
    study = Study(repo, freeze_rel)
    b = study.verify()
    d = L.ledger_dir(study.repo, b.identity["seeds_sha256"])
    guard = GD.accepted(d, b.freeze["limits"])
    body, episodes, used, close_sha = LC.load_success(run_dir)
    pairs = check_study(b, resolve(b.context, "admit"), body, episodes, used, d)
    return pairs, {"run_id": body["run_id"], "close_sha256": close_sha, "guard": guard, **b.identity}


def check_study(b, admit_fn, body, episodes, used, ledger_d):
    need(body["identity"] == b.identity, "the run belongs to another revision, freeze, runtime or input set")
    need(body["jobs"] == b.jobs and body["workers"] == b.freeze["workers"], "the run's jobs or workers differ from the freeze")
    import scorer as SC
    plan_fn = resolve(b.context, "plan")
    full = {nm: plan_fn(b.context, nm) for nm in b.jobs}
    plans = {nm: {k: (v[0], v[1]) for k, v in p.items()} for nm, p in full.items()}
    calls = L.check(ledger_d, body["run_id"], plans)
    replay_fn, decisions = resolve(b.context, "replay"), b.freeze["replay"]["decisions"]
    for nm in b.jobs:
        rec = loads(episodes[nm][0])
        need(rec.get("seeds") == {k: s for k, (s, _) in sorted(plans[nm].items())}, f"{nm}: record seeds differ from the plan")
        need(used[nm] == sha(jbytes(rec.get("seeds"))), f"{nm}: seeds differ from the confirmed ones")
        need(rec.get("draws") == calls[nm], f"{nm}: record's draws differ from the ledger")
        ev = rec.get("evidence")
        need(isinstance(ev, dict) and ev.get("roles") == {k: v[2] for k, v in sorted(full[nm].items())},
             f"{nm}: record's row roles differ from the plan")
        try:
            SC.score_episode(rec, episodes[nm][1], ledger_d)
        except (SC.Mismatch, KeyError, ValueError) as ex:
            need(False, f"{nm}: independent scorer: {ex}")
        try:
            RP.replay_episode(replay_fn, b.context, nm, rec, episodes[nm][1], decisions)
        except (SC.Mismatch, KeyError, ValueError, TypeError) as ex:
            need(False, f"{nm}: replay: {ex}")
    return admit_fn(b, episodes)


def draws(ep, plan):
    """The job's sampler-call ledger and row archive. plan: {key: (seed, rows, role)}, from the study's frozen plan.
    -> evidence.Rows; draw only through it."""
    import evidence as EV
    dr = L.Draws(ep.context["ledger"], ep.run_id, ep.name, {k: (v[0], v[1]) for k, v in plan.items()})
    return EV.Rows(dr, {k: v[2] for k, v in plan.items()})


def make_freeze(repo, code_head, files, *, training, seeds, reserved_seeds, episodes, workers, entry, import_roots,
                fixed_keys, limits, replay, learned_key_rule="stop_run", imports=()):
    """Freeze bytes for `code_head`. `imports`: module names to load first, so their distributions are recorded."""
    repo = Path(repo).resolve()
    for m in imports:
        importlib.import_module(m)
    blobs = Study(repo, "").blobs(code_head, files)
    return jbytes({"schema": SCHEMA, "code_head": code_head, "runtime": RK.runtime_identity(),
                   "files": {r: norm(r, blobs[r]) for r in sorted(files)}, "training": training, "seeds": seeds,
                   "reserved_seeds": sorted(reserved_seeds), "episodes": episodes, "workers": workers, "entry": entry,
                   "import_roots": import_roots, "dists": E.loaded_dists(repo), "fixed_keys": fixed_keys,
                   "learned_key_rule": learned_key_rule, "limits": limits,
                   "replay": replay})
