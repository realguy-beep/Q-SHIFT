"""P3 ledger, from P2 (Codex P1-01, P1-03; P2 review): the attempt, every sampler call, and a spend registry shared by every inventory.

Under `<git common dir>/qshift-ledger/`, shared by every worktree of the repository:

  spent/<seed>                       created exclusively before the sampler is called with that seed, whatever inventory
                                     it came from. A seed is drawn at most once in this repository, ever.
  <inventory sha256>/ATTEMPT.json    the one attempt for this seed inventory (before reservation).
  <inventory sha256>/PLAN.json       P3: every job's checked draw plan, bound to the attempt (digest in ATTEMPT.json).
                                     The broker draws from this plan only; it never calls the study's plan function.
  <inventory sha256>/brokers/<job>   P3: created once when the episode's broker starts; a second start is refused.
  <inventory sha256>/BOUND.json      the run id that holds it (after reservation).
  <inventory sha256>/seeds/<seed>.intent / .done     as in P1: intent before the call; shapes, dtypes and digests after.
  <inventory sha256>/labels/<job>.npz                the episode's evaluation labels, packed. Written by the broker
                                                     process only; never sent to the worker.
  <inventory sha256>/predictions/<job>.json          SHA-256 of every prediction the broker received, per key and arm.

Limits: one repository on one host; a clone elsewhere has its own registry. Anyone who can delete these files can reset
them; nothing is signed."""
from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import numpy as np

from strict import jbytes, loads, need

ROOT = "qshift-ledger"


class AttemptRefused(RuntimeError):
    pass


def write_new(path, data):
    with open(path, "xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def common_dir(repo):
    p = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "rev-parse", "--git-common-dir"],
                       capture_output=True, text=True)
    need(p.returncode == 0, "git rev-parse --git-common-dir failed")
    c = Path(p.stdout.strip())
    return (c if c.is_absolute() else Path(repo) / c).resolve() / ROOT


def ledger_dir(repo, seeds_sha256):
    need(len(seeds_sha256) == 64 and all(c in "0123456789abcdef" for c in seeds_sha256), "seed inventory hash")
    return common_dir(repo) / seeds_sha256


def spent_dir(ledger_d):
    return Path(ledger_d).parent / "spent"


def digest(a):
    a = np.ascontiguousarray(a)
    h = hashlib.sha256(f"{a.dtype.str}|{a.shape}|".encode())
    h.update(a.tobytes())
    return h.hexdigest()


def spent_anywhere(d, seeds):
    """P3 (Codex P2 P1-03): seeds drawn, or possibly drawn, anywhere in this repository's ledger: the registry, and
    the intents of every inventory folder, including the P1 launcher's, which wrote no registry entries."""
    root, sp = Path(d).parent, spent_dir(d)
    seen = {p.name for p in sp.iterdir()} if sp.is_dir() else set()
    if root.is_dir():
        for inv in root.iterdir():
            s = inv / "seeds"
            if inv.name != "spent" and s.is_dir():
                seen |= {p.name[:-len(".intent")] for p in s.iterdir() if p.name.endswith(".intent")}
    return sorted(str(x) for x in seeds if str(x) in seen)


def claim(d, info, seeds, plans_raw):
    """The one attempt for this inventory; refused if it was claimed, or if any of its seeds was ever drawn.
    P3 (Codex P2 P1-01): the checked draw plans are bound to the attempt: PLAN.json, whose digest ATTEMPT.json holds."""
    d = Path(d)
    sp = spent_dir(d)
    sp.mkdir(parents=True, exist_ok=True)
    gone = spent_anywhere(d, seeds)
    if gone:
        raise AttemptRefused(f"seeds already spent in this repository: {gone[:5]}")
    for sub in ("seeds", "labels", "predictions", "brokers"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    try:
        write_new(d / "ATTEMPT.json", jbytes({**info, "plan_sha256": hashlib.sha256(plans_raw).hexdigest()}))
    except FileExistsError:
        raise AttemptRefused("this seed inventory was already launched") from None
    write_new(d / "PLAN.json", plans_raw)


def bound_plans(d):
    """-> (plans {job: [entries]}, digest): the plans bound to this attempt, checked against ATTEMPT.json."""
    d = Path(d)
    raw = (d / "PLAN.json").read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    need(loads((d / "ATTEMPT.json").read_bytes()).get("plan_sha256") == h, "the bound plan differs from the attempt's")
    return loads(raw), h


def broker_started(d, run_id, job):
    """One broker per episode and attempt: a second initialization for the same job is refused."""
    try:
        write_new(Path(d) / "brokers" / job, jbytes({"run_id": run_id}))
    except FileExistsError:
        raise AttemptRefused(f"{job}: a broker was already started for this episode") from None


def bind(d, run_id):
    write_new(Path(d) / "BOUND.json", jbytes({"run_id": run_id}))


def bound_run(d):
    return loads((Path(d) / "BOUND.json").read_bytes()).get("run_id")


def intent(d, run_id, job, key, seed, rows):
    """Durable, exclusive, before the sampler call: the registry entry, then the inventory's intent."""
    try:
        write_new(spent_dir(d) / str(seed), jbytes({"inventory": Path(d).name, "run_id": run_id, "job": job, "key": key}))
    except FileExistsError:
        raise AttemptRefused(f"{job}: seed for {key} was already spent in this repository") from None
    write_new(Path(d) / "seeds" / f"{seed}.intent", jbytes({"run_id": run_id, "job": job, "key": key, "rows": rows}))


def done(d, run_id, job, key, seed, arrays):
    info = [{"shape": list(a.shape), "dtype": a.dtype.str, "sha256": digest(a)} for a in arrays]
    write_new(Path(d) / "seeds" / f"{seed}.done", jbytes({"run_id": run_id, "job": job, "key": key, "arrays": info}))
    return info


def check(d, run_id, plans):
    """plans {job: [entry with "key", "seed", "rows"]}: exactly these sampler calls, each with its intent, done and
    registry entry, all for this run. -> {job: {key: arrays info}}."""
    d = Path(d)
    need(bound_run(d) == run_id, "the ledger's attempt belongs to another run")
    want = {str(e["seed"]): (job, e["key"], e["rows"]) for job, p in plans.items() for e in p}
    need({p.name for p in (d / "brokers").iterdir()} == set(plans), "ledger: brokers started differ from the jobs")
    names = {p.name for p in (d / "seeds").iterdir()}
    need(names == {f"{s}{x}" for s in want for x in (".intent", ".done")}, "ledger: missing or unexpected sampler calls")
    out = {}
    for s, (job, k, rows) in want.items():
        it, dn = loads((d / "seeds" / f"{s}.intent").read_bytes()), loads((d / "seeds" / f"{s}.done").read_bytes())
        sp = loads((spent_dir(d) / s).read_bytes())
        need(it == {"run_id": run_id, "job": job, "key": k, "rows": rows}, f"ledger: intent for {job} {k}")
        need(sp == {"inventory": d.name, "run_id": run_id, "job": job, "key": k}, f"ledger: registry entry for {job} {k}")
        need(isinstance(dn, dict) and set(dn) == {"run_id", "job", "key", "arrays"} and
             (dn["run_id"], dn["job"], dn["key"]) == (run_id, job, k) and
             all(a["shape"][0] == rows for a in dn["arrays"]), f"ledger: done for {job} {k}")
        out.setdefault(job, {})[k] = dn["arrays"]
    return out
