"""P1 part 5 (Codex v11 evidence schema A and B, checklist item 3): decision traces, estimator bounds and replay.

The job records every controller decision in a `Trace`: an ordered list of {"block", "name", "output"}, where output
is a flat JSON object of the decided values (statistics, estimates, fit sets, the chosen key, and so on). The record
carries it as `trace`.

The freeze declares the decisions and their bounds:
    "replay": {"decisions": {name: {field: [lo, hi], ...}, ...}}
and names a replay entry point, "replay": "module:function". The function is the study's own controller, frozen with
the study, run as fn(context, job name, inputs) -> Trace items. `inputs` reads only what the controller may read:
  - detector rows and ordered counts of detector-only and calibration partitions;
  - observable labels of calibration partitions.
Evaluation partitions cannot be read at all: their detector rows go to the decoders, their labels to the scorer.

Admission (study_p1.check_study) then requires for every episode:
  1. the trace is well formed, every decision name is declared, every number in it is finite, and every bounded field
     is a number within its frozen bounds (a fitter that leaves its own parameter range is caught even though a
     replay with the same code would agree with it);
  2. the replay, run on the archived rows, reproduces the trace exactly (type-strict equality after JSON). A decision
     that depended on anything the replay cannot read (evaluation labels, unarchived rows, state from another
     episode) does not reproduce.

Limits: the replay runs the study's own frozen code. It shows that the recorded decisions follow from the archived,
role-allowed inputs; it does not show that the controller is correct. An independent re-implementation is a review
task. Exact equality assumes the frozen runtime: the same code, numpy and CPU arithmetic."""
from __future__ import annotations

import json
import math

import numpy as np

import scorer as SC
from strict import need, same


def _finite(v, where):
    if isinstance(v, dict):
        for k, x in v.items():
            need(type(k) is str, f"{where}: key")
            _finite(x, f"{where}.{k}")
    elif isinstance(v, list):
        for i, x in enumerate(v):
            _finite(x, f"{where}[{i}]")
    elif type(v) is float:
        need(math.isfinite(v), f"{where}: not finite")
    else:
        need(v is None or type(v) in (bool, int, str), f"{where}: {type(v).__name__} is not a JSON value")


def _plain(v):
    """numpy scalars and arrays to JSON types, exactly."""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


class Trace:
    def __init__(self):
        self.items = []

    def add(self, block, name, **output):
        need(type(block) is int and block >= 0 and type(name) is str and name, "trace: block and name")
        out = _plain(output)
        _finite(out, f"trace b{block} {name}")
        self.items.append({"block": block, "name": name, "output": out})


def check_decisions(spec):
    """The freeze's "replay" field."""
    need(isinstance(spec, dict) and set(spec) == {"decisions"} and isinstance(spec["decisions"], dict) and spec["decisions"],
         "replay: fields")
    for nm, fields in spec["decisions"].items():
        need(type(nm) is str and nm and isinstance(fields, dict), f"replay: decision {nm!r}")
        for f, b in fields.items():
            need(type(f) is str and isinstance(b, list) and len(b) == 2 and
                 all(type(x) in (int, float) and math.isfinite(x) for x in b) and b[0] <= b[1], f"replay: bounds of {nm}.{f}")


def check_trace(trace, decisions):
    need(isinstance(trace, list) and trace, "trace: missing")
    last = -1
    for it in trace:
        need(isinstance(it, dict) and set(it) == {"block", "name", "output"} and type(it["block"]) is int and
             isinstance(it["output"], dict), "trace: item")
        b, nm = it["block"], it["name"]
        need(b >= last, "trace: blocks out of order")
        last = b
        need(nm in decisions, f"trace: decision {nm!r} is not declared")
        _finite(it["output"], f"trace b{b} {nm}")
        for f, (lo, hi) in decisions[nm].items():
            v = it["output"].get(f)
            need(type(v) in (int, float), f"trace b{b} {nm}.{f}: missing or not a number")
            need(lo <= v <= hi, f"trace b{b} {nm}.{f} = {v} is outside its bounds [{lo}, {hi}]")


class Inputs:
    """What a replay may read of one episode's archive."""

    def __init__(self, rec, raw):
        self._m = SC._members(raw)
        self.roles = dict(rec["evidence"]["roles"])
        self._draws = rec["draws"]

    def _rows(self, key, part, i):
        return SC._unpack(self._m[f"{part}/{key}"], self._draws[key][i]["shape"])

    def detectors(self, key):
        r = self.roles.get(key)
        need(r in ("detector_only", "calibration"), f"replay may not read the rows of {key} ({r})")
        return self._rows(key, "detector_only" if r == "detector_only" else "calibration_det", 0)

    def counts(self, key):
        x = self.detectors(key)
        return x.astype(np.uint8).sum(axis=0).astype(np.int64), int(len(x))

    def labels(self, key):
        r = self.roles.get(key)
        need(r == "calibration", f"replay may not read the labels of {key} ({r})")
        return self._rows(key, "calibration_lab", 1)


def replay_episode(fn, context, name, rec, raw, decisions):
    """Raises Invalid unless the record's trace is in bounds and the replay reproduces it."""
    check_trace(rec.get("trace"), decisions)
    got = json.loads(json.dumps(_plain(fn(context, name, Inputs(rec, raw))), allow_nan=False))
    want = rec["trace"]
    if not same(got, want):
        diff = next((i for i, (a, b) in enumerate(zip(got, want)) if not same(a, b)), min(len(got), len(want)))
        at = want[diff] if diff < len(want) else got[diff] if diff < len(got) else None
        need(False, f"replay differs from the record at item {diff}"
             f" (block {at['block'] if at else '?'}, {at['name'] if at else '?'})")
