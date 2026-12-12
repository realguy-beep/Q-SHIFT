"""Attack study modules for test_survivors.py: PLAN.json and ATTEMPT.json swapped together in the middle of a guarded run
(the same plans, re-serialized, so the two files agree with each other but not with the run's digest).

fake_swap_import:step   swaps at import (fake_swap_import.py), i.e. when the step process resolves its step: after the
                        worker's own plan check, before the episode's broker starts, so that broker draws from the
                        swapped plan.
fake_swap:step          swaps at the first step it runs: after the first episode's broker started; the next episode's worker
                        meets the swapped plan.
Each swaps once per run (a marker beside the repository)."""
from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

import fake_study2 as F

FREEZE = "outputs/qshift_fb3/tests/FAKE_FREEZE.json"


def swap():
    import ledger2 as L
    repo = Path.cwd().resolve()
    marker = repo.parent / "plan_swapped"
    if marker.exists():
        return
    fz = json.loads((repo / FREEZE).read_text())
    d = L.ledger_dir(repo, fz["files"][fz["seeds"]])
    new = (json.dumps(json.loads((d / "PLAN.json").read_bytes()), indent=2) + "\n").encode()
    att = json.loads((d / "ATTEMPT.json").read_bytes())
    for f in ("PLAN.json", "ATTEMPT.json"):
        os.chmod(d / f, stat.S_IWRITE | stat.S_IREAD)
    (d / "PLAN.json").write_bytes(new)
    (d / "ATTEMPT.json").write_text(json.dumps({**att, "plan_sha256": hashlib.sha256(new).hexdigest()}))
    marker.write_text("1")


def step(ctx, job, t, state, view):
    swap()
    return F.step(ctx, job, t, state, view)
