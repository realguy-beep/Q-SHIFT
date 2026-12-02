"""FB3: the study's step function in its own process (P3's declared limit: a step in the runner's process could reach
the runner's variables through sys._getframe).

The runner (study_p2.IsolatedStep) starts one per episode, in the run and in each replay, as its child, so it is inside
the guard's job. It derives its import path and context from the committed freeze, as the broker does. Protocol (the
broker's framing):

  init <job> <index>   resolve the frozen step entry (environment and origin checks first)
  step <t> <new> <visible>
                       `new` lists the partitions that became visible at t, with their rows; `visible` lists every
                       partition visible at t. The process keeps the rows it was sent, checks that they are exactly the
                       visible ones (role, lag, no evaluation partition, labels only for calibration), builds a fresh
                       read-only View of copies, calls step and returns its actions and output. Its state stays here.
  close                re-run the environment and origin checks over every module loaded so far, reply, and end

Any error is reported and ends the process. Limits: process separation, not a sandbox (same user, same files)."""
from __future__ import annotations

import sys
from pathlib import Path


def main(freeze_rel):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import launch_p2
    repo = launch_p2.setup(freeze_rel)
    import study_p2 as S
    _, _, _, _, ctx = S.committed_freeze(repo, freeze_rel)
    serve(ctx, lambda: S.resolve(ctx, "step"), lambda: S.worker_check(ctx))


def serve(ctx, get_step, check, fin=None, fout=None):
    """The protocol loop. The run's step process (main) passes the frozen step's resolver and the environment and origin
    checks; Stage 2's fidelity episodes (fidelity_fb3.py) pass the study's step on the historical setup."""
    import broker as BR
    import study_p2 as S
    from strict import need
    lags = S._lags(ctx["replay"])
    fin, fout = fin or sys.stdin.buffer, fout or sys.stdout.buffer
    step, job, index, store, state = None, None, None, {}, None
    while True:
        try:
            head, arrays = BR.recv(fin)
        except EOFError:
            return
        try:
            if head["op"] == "init":
                need(step is None, "step process: initialized twice")
                check()
                step, job = get_step(), head["job"]
                index = {k: (int(u), r) for k, (u, r) in head["index"].items()}
                BR.send(fout, {})
            elif head["op"] == "step":
                need(step is not None, "step process: not initialized")
                t, it = int(head["t"]), iter(arrays)
                for k, role, has_lab in head["new"]:
                    u, r = index.get(k, (None, None))
                    need(k not in store and r == role and role in ("detector_only", "calibration") and u <= t - lags[role],
                         f"step process: {k} is not visible at block {t}")
                    need(bool(has_lab) == (role == "calibration"), f"step process: {k}: labels only for calibration")
                    det = next(it)
                    store[k] = (role, det, next(it) if has_lab else None)
                need(next(it, None) is None, "step process: unexpected rows")
                need(sorted(store) == head["visible"], "step process: visible partitions differ from the runner's")
                parts = {k: (r, S._ro(d), None if lab is None else S._ro(lab)) for k, (r, d, lab) in store.items()}
                state, actions, out = step(ctx, job, t, state, S.View(parts, t, index))
                BR.send(fout, {"actions": S._plain(actions), "output": S._plain(out)})
            elif head["op"] == "close":
                need(step is not None, "step process: not initialized")
                check()                                  # every module loaded by now, the lazily imported ones included
                BR.send(fout, {})
                return
            else:
                need(False, f"step process: unknown operation {head['op']!r}")
        except Exception as ex:      # noqa: BLE001  (reported to the runner, which fails the episode)
            BR.send(fout, {"error": f"{type(ex).__name__}: {ex}"})
            return

if __name__ == "__main__":
    main(sys.argv[1])
