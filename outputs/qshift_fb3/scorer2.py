"""Independent scorer for P3 runs (from P2; adds the manifest checks and splits the label-free checks). Standard library and numpy only; reads files only.

  python scorer2.py <run folder> <ledger folder> <output json>

For every committed episode it checks that
  - the archive has exactly the members the record's roles and arms imply, no duplicates, and no evaluation labels;
  - every archived partition, and every evaluation label set the broker wrote to the ledger, unpacks canonically to the
    shape the ledger recorded and has the ledger's digest;
  - the recorded ordered detector counts are the column sums of the archived rows;
  - every prediction has the digest the broker recorded when it received it (an equal-count change is caught);
and recounts each arm's errors. Scores exist only here: nothing is scored during the run. Exit 0 only if all match."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np


class Mismatch(Exception):
    pass


def _need(ok, what):
    if not ok:
        raise Mismatch(what)


def _digest(a):
    a = np.ascontiguousarray(a)
    h = hashlib.sha256(f"{a.dtype.str}|{a.shape}|".encode())
    h.update(a.tobytes())
    return h.hexdigest()


def _members(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = z.namelist()
    _need(len(names) == len(set(names)), "duplicate archive member")
    out = {}
    for n in names:
        _need(n.endswith(".npy"), f"archive member {n}")
        out[n[:-4]] = np.load(io.BytesIO(z.read(n)), allow_pickle=False)
    return out


def _unpack(bits, shape):
    _need(bits.dtype == np.uint8, "packed dtype")
    a = np.unpackbits(bits, axis=-1, count=shape[-1]).astype(bool)
    _need(list(a.shape) == list(shape), "unpacked shape")
    _need(np.array_equal(np.packbits(a, axis=-1), bits), "packed bytes are not canonical (padding bits set)")
    return a


def _calls_digest(ledger, seeds):
    h = hashlib.sha256()
    for k, sd in sorted(seeds.items()):
        for f in (ledger.parent / "spent" / str(sd), ledger / "seeds" / f"{sd}.intent", ledger / "seeds" / f"{sd}.done"):
            b = f.read_bytes()
            h.update(len(b).to_bytes(8, "little") + b)
    return h.hexdigest()


def check_episode(rec, raw, ledger, job, calls, cols=None):
    """Everything except the evaluation labels and the error counts (this is what the run itself checks).
    calls: {key: arrays info} from the ledger's done files. -> the archive's members."""
    ledger = Path(ledger)
    ev = rec["evidence"]
    roles, arms, man = ev["roles"], ev["arms"], ev["manifest"]
    _need(len(arms) == len(set(arms)) and arms, "arms")
    _need(isinstance(man, dict) and set(man) == {"plan_sha256", "labels_sha256", "predictions_sha256", "calls_sha256"},
          "manifest fields")
    want = set()
    for k, r in roles.items():
        want |= {"detector_only": {f"detector_only/{k}"}, "calibration": {f"calibration_det/{k}", f"calibration_lab/{k}"},
                 "evaluation": {f"evaluation_det/{k}"} | {f"prediction/{k}/{a}" for a in arms}}[r]
    m = _members(raw)
    _need(set(m) == want, f"archive members differ: missing {sorted(want - set(m))[:3]}, extra {sorted(set(m) - want)[:3]}")
    praw = (ledger / "predictions" / f"{job}.json").read_bytes()
    _need(hashlib.sha256(praw).hexdigest() == man["predictions_sha256"], "prediction digests differ from the manifest")
    preds = json.loads(praw)
    _need(preds == ev["predictions"], "record's prediction digests differ from the broker's")
    _need(set(preds) == {k for k, r in roles.items() if r == "evaluation"}, "predicted partitions differ")
    _need(set(rec["seeds"]) == set(roles) and _calls_digest(ledger, rec["seeds"]) == man["calls_sha256"],
          "the ledger's records differ from the manifest")
    _need(set(ev["counts"]) == {k for k, r in roles.items() if r != "evaluation"}, "counts: partitions differ")
    for k, r in sorted(roles.items()):
        info = calls[k]
        _need(len(info) == (1 if r == "detector_only" else 2) and all(i["dtype"] == np.dtype(bool).str for i in info),
              f"{k}: arrays")
        det = _unpack(m[{"detector_only": "detector_only", "calibration": "calibration_det",
                         "evaluation": "evaluation_det"}[r] + f"/{k}"], info[0]["shape"])
        _need(_digest(det) == info[0]["sha256"], f"{k}: detector rows differ from what the sampler returned")
        _need(cols is None or det.shape[1] == cols[k], f"{k}: detector width")
        if r == "calibration":
            lab = _unpack(m[f"calibration_lab/{k}"], info[1]["shape"])
            _need(_digest(lab) == info[1]["sha256"], f"{k}: calibration labels differ from what the sampler returned")
        if r != "evaluation":
            _need(ev["counts"][k] == {"k": [int(c) for c in det.sum(axis=0, dtype=np.int64)], "n": int(det.shape[0])},
                  f"{k}: recorded detector counts differ from the archived rows")
            continue
        _need(set(preds[k]) == set(arms), f"{k}: arms")
        for a in arms:
            p = _unpack(m[f"prediction/{k}/{a}"], [info[1]["shape"][0]])
            _need(_digest(p) == preds[k][a], f"{k}/{a}: prediction differs from the one the broker received")
    return m


def score_episode(rec, raw, ledger, job, calls, cols=None):
    """check_episode, then the evaluation labels against the manifest and the ledger, and the recount.
    -> {"totals": {arm: errors}, "partitions": {evaluation key: {arm: errors}}} (FB3: per partition as well, for
    per-block criteria). Arithmetic on the supplied evidence: it shows that the files agree, not who wrote them."""
    ledger = Path(ledger)
    m = check_episode(rec, raw, ledger, job, calls, cols)
    ev = rec["evidence"]
    roles, arms = ev["roles"], ev["arms"]
    lraw = (ledger / "labels" / f"{job}.npz").read_bytes()
    _need(hashlib.sha256(lraw).hexdigest() == ev["manifest"]["labels_sha256"], "the label file differs from the manifest")
    labels = _members(lraw)
    _need(set(labels) == {k for k, r in roles.items() if r == "evaluation"}, "evaluation label sets differ")
    totals, parts = {a: 0 for a in arms}, {}
    for k, r in sorted(roles.items()):
        if r != "evaluation":
            continue
        info = calls[k]
        lab = _unpack(labels[k], info[1]["shape"])
        _need(_digest(lab) == info[1]["sha256"], f"{k}: evaluation labels differ from what the sampler returned")
        parts[k] = {}
        for a in arms:
            p = _unpack(m[f"prediction/{k}/{a}"], [len(lab)])
            parts[k][a] = int((p != lab).sum())
            totals[a] += parts[k][a]
    return {"totals": totals, "partitions": parts}


def score_run(run, ledger):
    run, ledger, out = Path(run), Path(ledger), {}
    for d in sorted((run / "episodes").iterdir()):
        rec = json.loads((d / "record.json").read_bytes())
        calls = {}
        for k, s in rec["seeds"].items():
            dn = json.loads((ledger / "seeds" / f"{s}.done").read_bytes())
            _need(dn["key"] == k and dn["job"] == d.name, f"{d.name} {k}: ledger")
            calls[k] = dn["arrays"]
        out[d.name] = score_episode(rec, (d / "archive.npz").read_bytes(), ledger, d.name, calls)
    return out


def main(argv):
    run, ledger, dest = argv
    try:
        res = {"ok": True, "episodes": score_run(run, ledger)}
    except (Mismatch, KeyError, ValueError, OSError) as ex:
        res = {"ok": False, "error": f"{type(ex).__name__}: {ex}"}
    Path(dest).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
