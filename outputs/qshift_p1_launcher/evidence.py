"""P1 (Codex v11 NEW-5, "paired scoring and input-role separation"): role-labelled row archives for one episode.

Every draw goes through the ledger's `Draws` (intent before the call, digest after). The rows are kept here and
written into the episode's archive under role-labelled member names:

  detector_only/<key>          packed detector rows of a detector-only partition (no labels exist for it)
  calibration_det/<key>        packed detector rows of a labelled calibration partition
  calibration_lab/<key>        its packed observable labels (allowed to the policy, by the protocol)
  evaluation_det/<key>         packed detector rows of an evaluation partition
  evaluation_lab/<key>         its packed observable labels: never returned to the job
  prediction/<key>/<arm>       each arm's packed prediction for the evaluation rows, in row order

Every arm is scored on the same rows in the same order: row i of evaluation_det/<key> is row i of every prediction.
`errors(key, arm)` counts prediction != label inside this module. The job sees only the count. The independent
scorer (scorer.py) recounts from the archive and checks the arrays against the ledger's digests.

Ordered detector counts (part 5, Codex evidence schema B): for every detector-only and calibration partition the
per-detector counts of the archived rows, in detector order, are recorded in the metadata (`counts`), and `counts(key)`
gives the controller exactly those, computed from the same array that is archived. The scorer recomputes them from the
archive. Evaluation partitions have no counts: the controller is not meant to read their rows.

Limits: the separation is an interface, not a sandbox. Code running in the same process could reach the private
label arrays. The protocol and review must state that the job uses only this API."""
from __future__ import annotations

import io

import numpy as np

from strict import need

ROLES = ("detector_only", "calibration", "evaluation")


def _bits(a):
    a = np.asarray(a)
    need(a.dtype == np.bool_, "rows must be boolean")
    return np.packbits(a, axis=-1)


class Rows:
    """roles: {key: role}. draws: the ledger's Draws for the same job and plan."""

    def __init__(self, draws, roles):
        need(set(roles) == set(draws.plan) and set(roles.values()) <= set(ROLES), "row roles")
        self.draws, self.roles = draws, dict(roles)
        self.members, self._lab, self._n, self.errs, self._counts = {}, {}, {}, {}, {}

    def _role(self, key, want):
        need(self.roles.get(key) == want, f"{key} is not a {want} partition")

    def detectors(self, key, fn):
        """fn(seed, rows) -> boolean detector rows. Returns them."""
        self._role(key, "detector_only")
        det = self.draws.draw(key, fn)
        need(isinstance(det, np.ndarray) and det.ndim == 2, f"{key}: detector rows")
        self.members[f"detector_only/{key}"] = _bits(det)
        self._count(key, det)
        return det

    def labelled(self, key, fn):
        """fn -> (detectors, labels). Returns both (calibration labels are the policy's by the protocol)."""
        self._role(key, "calibration")
        det, lab = self.draws.draw(key, fn)
        need(det.ndim == 2 and lab.ndim == 1, f"{key}: calibration rows")
        self.members[f"calibration_det/{key}"], self.members[f"calibration_lab/{key}"] = _bits(det), _bits(lab)
        self._count(key, det)
        return det, lab

    def _count(self, key, det):
        self._counts[key] = (np.asarray(det, np.uint8).sum(axis=0).astype(np.int64), int(len(det)))

    def counts(self, key):
        """(per-detector counts in detector order, rows) of a drawn detector-only or calibration partition."""
        need(key in self._counts, f"{key}: no counts (not drawn, or an evaluation partition)")
        k, n = self._counts[key]
        return k.copy(), n

    def evaluation(self, key, fn):
        """fn -> (detectors, labels). Returns the detectors only."""
        self._role(key, "evaluation")
        det, lab = self.draws.draw(key, fn)
        need(det.ndim == 2 and lab.ndim == 1, f"{key}: evaluation rows")
        self.members[f"evaluation_det/{key}"], self.members[f"evaluation_lab/{key}"] = _bits(det), _bits(lab)
        self._lab[key], self._n[key] = lab, len(lab)
        return det

    def predict(self, key, arm, pred):
        """One arm's predictions for an evaluation partition, row for row. -> that arm's error count."""
        need(key in self._lab, f"{key}: no evaluation rows")
        need(isinstance(arm, str) and arm and "/" not in arm, "arm name")
        m = f"prediction/{key}/{arm}"
        need(m not in self.members, f"{key}/{arm}: predicted twice")
        pred = np.asarray(pred)
        need(pred.dtype == np.bool_ and pred.shape == (self._n[key],), f"{key}/{arm}: prediction shape")
        self.members[m] = _bits(pred)
        n = int((pred != self._lab[key]).sum())
        self.errs.setdefault(key, {})[arm] = n
        return n

    def finish(self, arms):
        """Every evaluation partition has a prediction from every arm. -> (archive bytes, row metadata for the record)."""
        for k in self._lab:
            need(set(self.errs.get(k, {})) == set(arms), f"{k}: arms predicted {sorted(self.errs.get(k, {}))}")
        buf = io.BytesIO()
        np.savez(buf, **self.members)
        meta = {"rows": {k: self.draws.plan[k][1] for k in sorted(self.roles)}, "roles": dict(sorted(self.roles.items())),
                "errors": {k: dict(sorted(v.items())) for k, v in sorted(self.errs.items())}, "arms": sorted(arms),
                "counts": {k: {"k": [int(c) for c in v[0]], "n": v[1]} for k, v in sorted(self._counts.items())}}
        return buf.getvalue(), meta
