"""FB2 section 2 (FB1's section 2 plus the IDK restriction): the ID arms (pure state machines) and the client of the identification process.

Causal: the key for block t is chosen from rows of blocks before t only. A decision at the alarm block a uses block
a - 1's detector rows (L = 1); at a + 1 it uses blocks a - 1 and a (L = 2)."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WAIT, ONE, TWO = "wait", "one", "two"


def _features():
    """ADAPT2's features.py (numpy only) by file path, so no ADAPT module enters this process's import path."""
    p = ROOT.parent / "qshift_adapt2" / "features.py"
    spec = importlib.util.spec_from_file_location("fb1_adapt2_features", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FT = _features()


class IdArm:
    """fallback: "w0f" (W0F's key, block by block), "hold" (the arm's own key at block a - 1) or "off" (bank:OFF).
    wait2: act only from a + 1 (ID2).
    FB2: expire (blocks; None = never) and no_off restrict when the identified key is used. Outside them the arm uses
    W0F's key (source "keep"). With the defaults the arm is FB1's, unchanged."""

    def __init__(self, fallback, wait2=False, expire=None, no_off=False):
        if fallback not in ("w0f", "hold", "off"):
            raise ValueError(fallback)
        if expire is not None and (not isinstance(expire, int) or expire < 1):
            raise ValueError(expire)
        self.fallback, self.wait2, self.expire, self.no_off = fallback, wait2, expire, no_off
        self.a, self.last, self.before, self.held = None, None, None, None

    def _fall(self, w0f_key):
        return {"w0f": w0f_key, "hold": self.before, "off": "bank:OFF"}[self.fallback]

    def step(self, t, alarm, w0f_key, decision):
        """decision(L) -> key or None ("none"); called only when needed. -> (key, source)."""
        if self.last is None:
            self.last = w0f_key
        if alarm:
            self.a, self.before, self.held = t, self.last, None
        if self.a is None:
            key, src = w0f_key, "w0f"
        elif t == self.a:
            k = None if self.wait2 else decision(1)
            key, src = (w0f_key, "wait") if self.wait2 else ((k, "id1") if k else (self._fall(w0f_key), "fallback"))
        elif t == self.a + 1:
            self.held = decision(2)
            key, src = (self.held, "id2") if self.held else (self._fall(w0f_key), "fallback")
        else:
            key, src = (self.held, "held") if self.held else (self._fall(w0f_key), "fallback")
        if src in ("id1", "id2", "held") and ((self.expire is not None and t - self.a >= self.expire) or
                                             (self.no_off and key == "bank:OFF")):
            key, src = w0f_key, "keep"
        self.last = key
        return key, src


class Ident:
    """Client of ident_child.py, started on first use; one JSON line per request."""

    def __init__(self, env=None):
        self.p, self.env, self.pairs, self.tau = None, env, None, None

    def start(self):
        env = {**(self.env or os.environ), "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        self.p = subprocess.Popen([sys.executable, "-B", str(ROOT / "ident_child.py")], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, cwd=ROOT, env=env)
        head = json.loads(self.p.stdout.readline())
        self.pairs, self.tau = head["pairs"], head["tau"]

    def ask(self, state, pre_k, pre_n, sums, n):
        if self.p is None:
            self.start()
        self.p.stdin.write(json.dumps({"state": state, "pre_k": [int(v) for v in pre_k], "pre_n": int(pre_n),
                                       "sums": [int(v) for v in sums], "n": int(n)}) + "\n")
        self.p.stdin.flush()
        r = self.p.stdout.readline()
        if not r:
            raise RuntimeError("the identification process ended")
        return json.loads(r)

    def sums(self, rows):
        if self.p is None:
            self.start()
        return FT.sums(rows, self.pairs)

    def close(self):
        if self.p is not None:
            self.p.stdin.close()
            if self.p.wait(60):
                raise RuntimeError("the identification process failed")
            self.p = None


def class_key(res, classes):
    """Decision -> key, or None for "none". classes: SELECTION_FB2's list. A class that does not build is "none"."""
    if not res["accept"]:
        return None
    c = res["class"]
    if c < 0:
        return "bank:OFF"
    e = classes[c]
    if not e["builds"]:
        return None
    return "bank:" + e["bank"] if e["bank"] else f"class:{c}"


class Episode:
    """The alarm-time computations shared by every ID arm in one episode."""

    def __init__(self, ident, classes):
        self.ident, self.classes, self.log = ident, classes, []
        self.pre = None

    def at_alarm(self, t, cnt, w0f_key_a2):
        """Pre-change window: blocks t-7 .. t-2 (at most 12,000 rows, none from block t-1 or later)."""
        lo = max(0, t - 7)
        self.pre = (sum(c[0] for c in cnt[lo:t - 1]), sum(c[1] for c in cnt[lo:t - 1]),
                    w0f_key_a2.split(":", 1)[1] if w0f_key_a2.startswith("bank:") else "OFF", lo)
        self.cache = {}

    def decision(self, t_alarm, dets, L):
        if L not in self.cache:
            k, n, st, lo = self.pre
            rows = dets[t_alarm - 1:t_alarm - 1 + L]
            if len(rows) != L or t_alarm - 1 + L > len(dets):
                raise RuntimeError("identification rows")
            s = sum(self.ident.sums(x) for x in rows)
            r = self.ident.ask(st, k, n, s, sum(len(x) for x in rows))
            r.update({"alarm": t_alarm, "L": L, "pre_state": st, "pre_lo": lo, "pre_n": int(n)})
            r["key"] = class_key(r, self.classes)
            self.cache[L] = r
            self.log.append(r)
        return self.cache[L]["key"]
