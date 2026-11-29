"""P1 (Codex v11 checklist "seed screening and sampler-call provenance"; FB2 review F01): an attempt and sampler-call
ledger that lives outside every run folder.

Where: `<git common dir>/qshift-ledger/<seed inventory sha256>/`. Every worktree of a repository shares its common
dir, so neither moving or renaming a run folder nor opening a new worktree resets it. It is never tracked or pushed.

  ATTEMPT.json            created once (exclusive create, fsynced) when a study's seed inventory is first launched,
                          before the run folder is reserved. A second launch on the same inventory is refused, whatever
                          the run folder. A further attempt needs a new freeze with fresh seeds.
  BOUND.json              created once right after the reservation: the run id that holds the attempt. Draws and
                          admission accept only that run.
  seeds/<seed>.intent     created exclusively and fsynced before the sampler is called with that seed: run, job, key,
                          expected rows. A seed whose intent exists can never be drawn again ("possibly sampled").
  seeds/<seed>.done       written after the call returned and its arrays passed the shape check: their shapes, dtypes
                          and SHA-256 digests.

An intent without a done means the call may have sampled and its output is unaccounted for; that seed is spent.

Limits: one host. A fresh clone elsewhere has its own common dir. Anyone who can delete the ledger folder can reset
it, and nothing here is signed. Row identity is (seed key, row index) within each returned array; the digests bind
the arrays the job received, not what it later did with them."""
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


def ledger_dir(repo, seeds_sha256):
    p = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "rev-parse", "--git-common-dir"],
                       capture_output=True, text=True)
    need(p.returncode == 0, "git rev-parse --git-common-dir failed")
    common = Path(p.stdout.strip())
    if not common.is_absolute():
        common = Path(repo) / common
    need(len(seeds_sha256) == 64 and all(c in "0123456789abcdef" for c in seeds_sha256), "seed inventory hash")
    return (common.resolve() / ROOT / seeds_sha256)


def claim(d, info):
    """The one attempt for this seed inventory. Raises AttemptRefused if any earlier launch claimed it."""
    d = Path(d)
    (d / "seeds").mkdir(parents=True, exist_ok=True)
    try:
        write_new(d / "ATTEMPT.json", jbytes(info))
    except FileExistsError:
        try:
            prev = loads((d / "ATTEMPT.json").read_bytes())
        except Exception:      # noqa: BLE001  (an unreadable claim still refuses)
            prev = "unreadable"
        raise AttemptRefused(f"this seed inventory was already launched: {prev}") from None


def bind(d, run_id):
    write_new(Path(d) / "BOUND.json", jbytes({"run_id": run_id}))


def bound_run(d):
    return loads((Path(d) / "BOUND.json").read_bytes()).get("run_id")


def _digest(a):
    a = np.ascontiguousarray(a)
    h = hashlib.sha256(f"{a.dtype.str}|{a.shape}|".encode())
    h.update(a.tobytes())
    return h.hexdigest()


class Draws:
    """One job's sampler calls. plan: {key: (seed, rows)}. Each key is drawn once, through `draw`."""

    def __init__(self, d, run_id, job, plan):
        self.d, self.run_id, self.job = Path(d), run_id, job
        need(isinstance(plan, dict) and plan, "draw plan")
        seeds = [s for s, _ in plan.values()]
        need(len(set(seeds)) == len(seeds), f"{job}: planned seeds repeat")
        self.plan, self.done = dict(plan), {}
        need(bound_run(self.d) == run_id, f"{job}: this run does not hold the ledger's attempt")

    def draw(self, key, fn):
        """fn(seed, rows) -> array or tuple of arrays, each with `rows` rows."""
        need(key in self.plan, f"{self.job}: {key} is not planned")
        need(key not in self.done, f"{self.job}: {key} drawn twice")
        seed, rows = self.plan[key]
        base = self.d / "seeds" / str(seed)
        try:
            write_new(base.with_suffix(".intent"), jbytes({"run_id": self.run_id, "job": self.job, "key": key, "rows": rows}))
        except FileExistsError:
            raise AttemptRefused(f"{self.job}: seed for {key} was already drawn or possibly drawn") from None
        self.done[key] = None
        out = fn(seed, rows)
        arrays = out if isinstance(out, tuple) else (out,)
        need(arrays and all(isinstance(a, np.ndarray) and a.ndim >= 1 and a.shape[0] == rows for a in arrays),
             f"{self.job}: {key} returned the wrong shape")
        info = [{"shape": list(a.shape), "dtype": a.dtype.str, "sha256": _digest(a)} for a in arrays]
        write_new(base.with_suffix(".done"), jbytes({"run_id": self.run_id, "job": self.job, "key": key, "arrays": info}))
        self.done[key] = info
        return out

    def finish(self):
        """-> {key: seed} of what was drawn, which must be the whole plan."""
        need(set(self.done) == set(self.plan) and all(v is not None for v in self.done.values()),
             f"{self.job}: planned draws missing")
        return {k: self.plan[k][0] for k in sorted(self.plan)}


def check(d, run_id, plans):
    """Admission: plans {job: {key: (seed, rows)}}. Every planned seed has exactly its intent and done for this run and
    job; nothing else was drawn under this inventory. -> {job: {key: arrays info}}."""
    d = Path(d)
    need(bound_run(d) == run_id, "the ledger's attempt belongs to another run")
    want = {str(s): (job, k, rows) for job, p in plans.items() for k, (s, rows) in p.items()}
    names = {p.name for p in (d / "seeds").iterdir()}
    need(names == {f"{s}{x}" for s in want for x in (".intent", ".done")}, "ledger: missing or unexpected sampler calls")
    out = {}
    for s, (job, k, rows) in want.items():
        it = loads((d / "seeds" / f"{s}.intent").read_bytes())
        dn = loads((d / "seeds" / f"{s}.done").read_bytes())
        need(it == {"run_id": run_id, "job": job, "key": k, "rows": rows}, f"ledger: intent for {job} {k}")
        need(isinstance(dn, dict) and set(dn) == {"run_id", "job", "key", "arrays"} and
             (dn["run_id"], dn["job"], dn["key"]) == (run_id, job, k) and
             all(a["shape"][0] == rows for a in dn["arrays"]), f"ledger: done for {job} {k}")
        out.setdefault(job, {})[k] = dn["arrays"]
    return out

