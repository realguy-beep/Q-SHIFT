"""P2 sampling broker (Codex P1-01, P1-02): the only process that calls the sampler or holds evaluation labels.

The worker starts one broker per episode (`python -B -E -s broker.py <freeze>`), as its child, so it is inside the
guard's job. The broker sets its own import path from the committed freeze, checks its environment, and builds the
episode's draw plan itself, from the frozen plan entry and the frozen seed book. It then serves, in the frozen order:

  draw <key>          the next planned partition only. Registry entry and intent first (ledger2), then the frozen
                      sampler, then the shape checks (rows, detector width, roles), then the digests.
                      Returns detector rows; and the labels for a calibration partition. Never an evaluation label.
  predict <key> <arm> one prediction per evaluation partition and declared arm, row for row. Returns nothing: no score
                      or error count exists anywhere during the run.
  finish              every partition drawn and every arm predicted. Writes the evaluation labels and the prediction
                      digests into the ledger, and returns the archive (without evaluation labels) and its metadata.

Limits: process separation, not a sandbox: the worker runs as the same user and could read the broker's memory or the
ledger files with operating-system calls. The protocol never sends it a label."""
from __future__ import annotations

import io
import json
import struct
import sys
from pathlib import Path

import numpy as np

ROLES = ("detector_only", "calibration", "evaluation")


# ------------------------------------------------------------------ framing: a JSON header, then npy arrays
def send(f, head, arrays=()):
    blobs = []
    for a in arrays:
        b = io.BytesIO()
        np.save(b, np.ascontiguousarray(a), allow_pickle=False)
        blobs.append(b.getvalue())
    h = json.dumps({**head, "n_arrays": len(blobs)}).encode()
    f.write(struct.pack("<Q", len(h)) + h + b"".join(struct.pack("<Q", len(b)) + b for b in blobs))
    f.flush()


def _read(f, n):
    b = f.read(n)
    if len(b) != n:
        raise EOFError("broker stream ended")
    return b


def recv(f):
    h = json.loads(_read(f, struct.unpack("<Q", _read(f, 8))[0]))
    arrays = [np.load(io.BytesIO(_read(f, struct.unpack("<Q", _read(f, 8))[0])), allow_pickle=False)
              for _ in range(h.pop("n_arrays"))]
    return h, arrays


# ------------------------------------------------------------------ the broker's state for one episode
class Broker:
    def __init__(self, ledger_d, run_id, job, plan, sampler, arms, context):
        from strict import need
        need(arms and len(set(arms)) == len(arms), "arms")
        self.d, self.run_id, self.job, self.plan, self.sampler = Path(ledger_d), run_id, job, plan, sampler
        self.arms, self.ctx, self.i = list(arms), context, 0
        self.members, self.counts, self.done, self._lab, self.pred = {}, {}, {}, {}, {}

    def draw(self, key):
        import ledger2 as L
        from strict import need
        need(self.i < len(self.plan), f"{self.job}: {key} is beyond the frozen plan")
        e = self.plan[self.i]
        need(e["key"] == key, f"{self.job}: draw {key} out of the frozen order (next is {e['key']})")
        self.i += 1
        L.intent(self.d, self.run_id, self.job, key, e["seed"], e["rows"])
        out = self.sampler(self.ctx, self.job, dict(e))
        arrays = out if isinstance(out, tuple) else (out,)
        want = 1 if e["role"] == "detector_only" else 2
        need(len(arrays) == want and all(isinstance(a, np.ndarray) and a.dtype == np.bool_ for a in arrays),
             f"{self.job}: {key} returned the wrong arrays")
        det = arrays[0]
        need(det.shape == (e["rows"], e["cols"]), f"{self.job}: {key} returned shape {det.shape}, not {(e['rows'], e['cols'])}")
        need(want == 1 or arrays[1].shape == (e["rows"],), f"{self.job}: {key} returned labels of the wrong shape")
        self.done[key] = L.done(self.d, self.run_id, self.job, key, e["seed"], arrays)
        part = {"detector_only": "detector_only", "calibration": "calibration_det", "evaluation": "evaluation_det"}[e["role"]]
        self.members[f"{part}/{key}"] = np.packbits(det, axis=-1)
        if e["role"] == "evaluation":
            self._lab[key] = arrays[1]
            return [det]
        self.counts[key] = {"k": [int(c) for c in det.sum(axis=0, dtype=np.int64)], "n": int(e["rows"])}
        if e["role"] == "calibration":
            self.members[f"calibration_lab/{key}"] = np.packbits(arrays[1])
            return [det, arrays[1]]
        return [det]

    def predict(self, key, arm, pred):
        from strict import need
        need(key in self._lab, f"{self.job}: {key} is not a drawn evaluation partition")
        need(arm in self.arms, f"{self.job}: arm {arm!r} is not declared")
        m = f"prediction/{key}/{arm}"
        need(m not in self.members, f"{self.job}: {key}/{arm} predicted twice")
        need(isinstance(pred, np.ndarray) and pred.dtype == np.bool_ and pred.shape == self._lab[key].shape,
             f"{self.job}: {key}/{arm} prediction shape")
        import ledger2 as L
        self.members[m] = np.packbits(pred)
        self.pred.setdefault(key, {})[arm] = L.digest(pred)

    def finish(self):
        import ledger2 as L
        from strict import jbytes, need
        need(self.i == len(self.plan), f"{self.job}: planned draws missing")
        for k in self._lab:
            need(set(self.pred.get(k, {})) == set(self.arms), f"{self.job}: {k}: arms predicted {sorted(self.pred.get(k, {}))}")
        lab = io.BytesIO()
        np.savez(lab, **{k: np.packbits(v) for k, v in sorted(self._lab.items())})
        L.write_new(self.d / "labels" / f"{self.job}.npz", lab.getvalue())
        L.write_new(self.d / "predictions" / f"{self.job}.json", jbytes(self.pred))
        buf = io.BytesIO()
        np.savez(buf, **self.members)
        meta = {"roles": {e["key"]: e["role"] for e in self.plan}, "rows": {e["key"]: e["rows"] for e in self.plan},
                "arms": sorted(self.arms), "counts": dict(sorted(self.counts.items())), "predictions": self.pred}
        return buf.getvalue(), meta, {e["key"]: e["seed"] for e in self.plan}


# ------------------------------------------------------------------ the worker's side
class Client:
    def __init__(self, ctx, run_id, job):
        import subprocess
        here = Path(__file__).resolve().parent
        self.p = subprocess.Popen([sys.executable, "-B", "-E", "-s", str(here / "broker.py"), ctx["freeze_rel"]],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=ctx["repo"])
        self.call({"op": "init", "context": ctx, "run_id": run_id, "job": job})

    def call(self, head, arrays=()):
        from strict import need
        send(self.p.stdin, head, arrays)
        h, out = recv(self.p.stdout)
        need("error" not in h, f"broker: {h.get('error')}")
        return h, out

    def draw(self, key):
        return self.call({"op": "draw", "key": key})[1]

    def predict(self, key, arm, pred):
        self.call({"op": "predict", "key": key, "arm": arm}, [pred])

    def finish(self):
        h, out = self.call({"op": "finish"})
        return out[0].tobytes(), h["meta"], h["seeds"]

    def close(self):
        try:
            self.p.stdin.close()
        finally:
            self.p.wait(60)


# ------------------------------------------------------------------ the broker process
def main(freeze_rel):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import launch_p2
    launch_p2.setup(freeze_rel)
    import study_p2 as S
    from strict import Invalid
    fin, fout, b = sys.stdin.buffer, sys.stdout.buffer, None
    while True:
        try:
            head, arrays = recv(fin)
        except EOFError:
            return
        try:
            op = head["op"]
            if op == "init":
                ctx = head["context"]
                S.worker_check(ctx)
                b = Broker(ctx["ledger"], head["run_id"], head["job"], S.full_plan(ctx, head["job"]),
                           S.resolve(ctx, "sampler"), ctx["arms"], ctx)
                send(fout, {})
            elif op == "draw":
                send(fout, {}, b.draw(head["key"]))
            elif op == "predict":
                b.predict(head["key"], head["arm"], arrays[0])
                send(fout, {})
            elif op == "finish":
                raw, meta, seeds = b.finish()
                send(fout, {"meta": meta, "seeds": seeds}, [np.frombuffer(raw, np.uint8)])
            else:
                raise Invalid(f"unknown operation {op!r}")
        except Exception as ex:      # noqa: BLE001  (reported to the worker, which fails the episode)
            send(fout, {"error": f"{type(ex).__name__}: {ex}"})
            if not isinstance(ex, Invalid):
                return


if __name__ == "__main__":
    main(sys.argv[1])
