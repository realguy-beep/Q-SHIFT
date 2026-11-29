"""Independent scorer for P1 row archives (Codex v11 NEW-5). Imports no study, lifecycle or evidence code: only the
standard library and numpy, reading the run folder and the ledger as files.

  python scorer.py <run folder> <ledger folder> <output json>

For every committed episode it checks that
  - the archive has exactly the role-labelled members its record declares (no duplicates, nothing extra);
  - every archived partition, unpacked to the shape the ledger recorded, has the ledger's SHA-256 digest, so the rows
    are the rows the sampler returned;
  - every arm has one prediction per evaluation row, on the same rows;
  - the record's ordered detector counts of every detector-only and calibration partition are the column sums of the
    archived rows (part 5);
and it recounts each arm's errors (prediction != label) and compares them with the record.
Exit status 0 only if everything matches. The output lists per-episode, per-arm error totals."""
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
        a = np.load(io.BytesIO(z.read(n)), allow_pickle=False)
        out[n[:-4]] = a
    return out


def _unpack(bits, shape):
    _need(bits.dtype == np.uint8, "packed dtype")
    a = np.unpackbits(bits, axis=-1, count=shape[-1]).astype(bool)
    _need(list(a.shape) == list(shape), "unpacked shape")
    _need(np.array_equal(np.packbits(a, axis=-1), bits), "packed bytes are not canonical (padding bits set)")
    return a


def score_episode(rec, raw, ledger):
    ev, draws, seeds = rec["evidence"], rec["draws"], rec["seeds"]
    roles, arms = ev["roles"], ev["arms"]
    want = set()
    for k, role in roles.items():
        if role == "detector_only":
            want.add(f"detector_only/{k}")
        elif role == "calibration":
            want |= {f"calibration_det/{k}", f"calibration_lab/{k}"}
        elif role == "evaluation":
            want |= {f"evaluation_det/{k}", f"evaluation_lab/{k}"} | {f"prediction/{k}/{a}" for a in arms}
        else:
            raise Mismatch(f"role {role}")
    m = _members(raw)
    _need(set(m) == want, f"archive members differ: missing {sorted(want - set(m))[:3]}, extra {sorted(set(m) - want)[:3]}")
    totals = {a: 0 for a in arms}
    counted = {k for k, r in roles.items() if r in ("detector_only", "calibration")}
    _need(isinstance(ev.get("counts"), dict) and set(ev["counts"]) == counted, "counts: partitions differ")
    for k, role in sorted(roles.items()):
        done = json.loads((Path(ledger) / "seeds" / f"{seeds[k]}.done").read_bytes())
        _need(done["key"] == k and done["arrays"] == draws[k], f"{k}: record's draws differ from the ledger")
        parts = {"detector_only": ["detector_only"], "calibration": ["calibration_det", "calibration_lab"],
                 "evaluation": ["evaluation_det", "evaluation_lab"]}[role]
        _need(len(parts) == len(done["arrays"]), f"{k}: arrays")
        got = []
        for p, info in zip(parts, done["arrays"]):
            _need(info["dtype"] == np.dtype(bool).str, f"{k}: dtype")
            a = _unpack(m[f"{p}/{k}"], info["shape"])
            _need(_digest(a) == info["sha256"], f"{k}: {p} rows differ from what the sampler returned")
            got.append(a)
        if role != "evaluation":
            k_rec = ev["counts"][k]
            col = got[0].sum(axis=0, dtype=np.int64)
            _need(k_rec == {"k": [int(c) for c in col], "n": int(got[0].shape[0])},
                  f"{k}: recorded detector counts differ from the archived rows")
        if role == "evaluation":
            lab = got[1]
            for a in arms:
                pred = _unpack(m[f"prediction/{k}/{a}"], [len(lab)])
                n = int((pred != lab).sum())
                _need(ev["errors"][k][a] == n, f"{k}/{a}: record says {ev['errors'][k][a]} errors, recount {n}")
                totals[a] += n
    return totals


def score_run(run, ledger):
    run, out = Path(run), {}
    for d in sorted((run / "episodes").iterdir()):
        rec = json.loads((d / "record.json").read_bytes())
        out[d.name] = score_episode(rec, (d / "archive.npz").read_bytes(), ledger)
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
