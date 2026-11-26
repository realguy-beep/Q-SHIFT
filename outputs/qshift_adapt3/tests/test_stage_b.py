"""Stage B checks without sampling from any circuit: random bits, exact means, synthetic tables and fake runs."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PKG = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG))
import stage_b as B  # noqa: E402,I001
from stage_b import A1, A2, C, FT, Q, R, S  # noqa: E402

BANK = [("SEEN", len(C.support(s)), tuple(C.support(s)), v) for s, v in R.bank_signatures().items()]
_FITS, _R = {}, {}


def fit(fam, g):
    if (fam, g) not in _FITS:
        _FITS[fam, g] = B.Fit(fam, g)
    return _FITS[fam, g]


def rules():
    if not _R:
        _R.update({f: A2.Rule(f, BANK) for f in A2.FAMS})
    return _R


def check_values():
    rng = np.random.default_rng(1)
    for fam, g in (("F0", 0.9), ("F0", 1.15), ("F1", 1.05)):
        f = fit(fam, g)
        Z = f.mu0[:, None] + 0.02 * rng.normal(size=(len(f.mu0), 3))
        for s in BANK[:2]:
            sg = Q.burst_signs(s[3], R.features(fam))
            v = f.values(sg, Z)
            assert v.shape == (13, 3)
            for i in range(3):
                w = B.slow_values(f, sg, Z[:, i])
                assert np.abs(v[:, i] / w - 1).max() < 1e-9
        assert abs(f.values(None, Z)[0, 0] / B.slow_values(f, None, Z[:, 0])[0] - 1) < 1e-9


def check_smallest():
    v = np.array([[3., 1.], [2., 5.], [4., 0.5]])
    a, i = B.smallest(v)
    assert a.tolist() == [2., 0.5] and i.tolist() == [1, 2]


def synthetic():
    """One family/block pair per key; every key gets the same values."""
    res = []

    def add(group, truth, c, r0, t, n, beat=False, q=0.01):
        for _ in range(n):
            e = {"name": "x", "group": group, "truth": truth, "weight": 3, "f": 0.94, "q": q, "carry": 1.0}
            for fam in A2.FAMS:
                for L in A2.LS:
                    k = f"{fam}/L{L}"
                    e.update({k: [c, r0], k + "/T": [t, 0.02 if t > 400 else 0.01], k + "/beaten_by_weight4": beat})
            res.append(e)
    for i in range(1, 416):
        add("CAL", 0, 0, i * 2.0, float(i), 1)
    add("IN", 5, 5, 1.0, 412.0, 405)                                # boundary: accepted
    add("IN", 5, 5, 1.0, 412.5, 5)                                  # rejected
    add("IN", 5, 6, 1.0, 3.0, 8)                                    # wrong, accepted
    add("OUT5", -2, 3, 9e9, 1.0, 20)
    add("OUT5", -2, 3, 1.0, 999.0, 378)
    add("OUT5", -2, -1, 1.0, 1.0, 2, q=0.008)
    add("OUT4", -2, 3, 1.0, 1.0, 100, beat=True, q=0.008)
    add("OUT4", -2, 3, 1.0, 999.0, 664)
    add("NULL", -1, -1, 1.0, 1.0, 199)
    add("NULL", -1, 2, 1.0, 1.0, 1)
    return res


def check_table():
    res = synthetic()
    t = B.table(res)
    o = t["F1/L1"]
    assert o["tau"] == {"R0": 824.0, "R1": 412.0}
    g = o["R1"]["groups"]
    assert (g["IN"]["right"], g["IN"]["wrong"], g["IN"]["named_right"]) == (405, 8, 410)
    assert (g["OUT5"]["accepted"], g["OUT5"]["accepted_as_OFF"], g["OUT4"]["accepted"], g["NULL"]["wrong"]) == (22, 2, 100, 1)
    assert o["R1"]["pass"] == {"C1": True, "C2": False, "C3": True, "C3b": False, "C4": True}
    w = o["R1"]["without_q0.008"]
    assert (w["groups"]["OUT5"]["n"], w["groups"]["OUT4"]["accepted"], w["groups"]["NULL"]["n"]) == (398, 0, 200)
    assert o["R0"]["groups"]["OUT5"]["accepted"] == 380 and o["R0"]["groups"]["OUT4"]["accepted"] == 764
    assert "OUT4" not in o["R2"]["groups"] and "C3b" not in o["R2"]["pass"]
    assert o["R2"]["groups"]["OUT5"]["accepted"] == 22
    assert o["T_at_top_of_grid"]["OUT5"] == 378
    r = B.reading(t)
    assert (r["SUPPORTED"], r["evaluable"], r["reject_line_stops"]) == (False, True, True)
    json.dumps([res, t, r], default=float)


def check_r2():
    """R2 rejects when a weight-4 template beats the named class, and only then."""
    e = synthetic()[0]
    tau = {"R0": 1e9, "R1": 1e9}
    assert B.accepted(e, "F1/L1", "R2", tau)
    e["F1/L1/beaten_by_weight4"] = True
    assert not B.accepted(e, "F1/L1", "R2", tau) and B.accepted(e, "F1/L1", "R1", tau)


class Checks(unittest.TestCase):
    def test_no_sampling_here(self):
        with self.assertRaises(AssertionError):
            S.m.build_base_circuit(S.SPEC).compile_detector_sampler()

    def test_values(self):
        check_values()

    def test_smallest(self):
        check_smallest()

    def test_table(self):
        check_table()

    def test_r2(self):
        check_r2()

    def test_zero(self):
        B.check_zero({1.0: fit("F1", 1.0)}, BANK, np.random.default_rng(0))

    def test_reading_all_pass(self):
        t = {"F1/L1": {"R1": {"pass": dict.fromkeys(("C1", "C2", "C3", "C3b", "C4"), True)}}}
        self.assertTrue(B.reading(t)["SUPPORTED"])
        self.assertFalse(B.reading(t)["reject_line_stops"])
        for k in ("C1", "C2", "C3", "C3b", "C4"):
            u = copy.deepcopy(t)
            u["F1/L1"]["R1"]["pass"][k] = False
            r = B.reading(u)
            self.assertFalse(r["SUPPORTED"])
            self.assertEqual(r["reject_line_stops"], k in ("C3", "C3b"))
            self.assertEqual(r["evaluable"], k != "C1")

    def test_templates(self):
        rl = rules()["F0"]
        feats = R.features("F0")
        sg = B.design4_signs(feats)
        self.assertEqual(len(sg), 764)
        mu = Q.model_mean(A1.base_at(feats, 1.0), sg[10], 0.01)
        D = np.array([mu, Q.model_mean(A1.base_at(feats, 1.0), Q.burst_signs(BANK[1][3], feats), 0.01)]).T - rl.off0[:, None]
        t, w = B.template_scores(rl, sg, 1.0, D), B.winner_scores(rl, 1.0, D)
        self.assertEqual((t < w).tolist(), [True, False])

    def test_samples(self):
        rows = B.samples()
        sp, cat = S.split(), {x[3] for x in A1.classes_in()}
        self.assertEqual(len({r[0] for r in rows}), 2197)
        self.assertFalse(any(sp.get(r[3]) == "HELD" or r[3] == A1.x09_signature() for r in rows))
        self.assertTrue(all((r[3] in cat) == (r[1] in ("IN", "CAL")) for r in rows if r[1] != "NULL"))
        self.assertTrue(all(len(r[2]) == 5 and r[3] not in sp for r in rows if r[1] == "OUT5"))
        self.assertEqual(sum(A2.PRE + A2.ROWS * 2 for _ in rows), 35_152_000)

    def test_run_needs_the_hash(self):
        with mock.patch.object(B.limits, "enforce"), mock.patch.object(B, "verify", lambda: {"freeze_sha256": "a" * 64}), \
                mock.patch.object(B, "draw", side_effect=AssertionError("drew")), tempfile.TemporaryDirectory() as t:
            for bad in ("", "b" * 64):
                with self.assertRaises(SystemExit):
                    B.run(Path(t) / "r", bad)
            self.assertFalse((Path(t) / "r").exists())

    def test_deps_need_go(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "R.json"
            p.write_text('{"reading": "PARTIAL"}')
            with mock.patch.object(B, "READA", p), mock.patch.object(B.SA, "deps_ok", lambda: True):
                self.assertFalse(B.deps_ok())

    def test_fake_run_journal_and_loading(self):
        rows = [r for r in B.samples() if r[1] == "NULL"][:3]
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            B.draw(d, rows, "", {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, fake=True)
            with self.assertRaises(SystemExit):
                B.load(d, rows)
            (d / "DONE.json").write_text("{}")
            self.assertEqual(len(B.load(d, rows)), 6)
            with self.assertRaises(FileExistsError):
                B.draw(d, rows, "", dict(os.environ), fake=True)
            good = {n: (d / n).read_text() for n in ("journal.jsonl", "stats.jsonl")}
            ls, st = good["journal.jsonl"].splitlines(), good["stats.jsonl"].splitlines()
            bad_seed = json.dumps({**json.loads(ls[0]), "seed": A2.seed(rows[0][0], "pre")}, sort_keys=True)   # ADAPT2's prefix
            short = json.loads(st[1])
            short["sums"] = short["sums"][:1]
            for name, x in (("journal.jsonl", ls[:-1]), ("journal.jsonl", [bad_seed, *ls[1:]]), ("journal.jsonl", ls + ls[:2]),
                            ("journal.jsonl", [ls[1], ls[0], *ls[2:]]), ("stats.jsonl", st[:-1]), ("stats.jsonl", [st[1], st[0], *st[2:]]),
                            ("stats.jsonl", [st[0], json.dumps(short), *st[2:]]),
                            ("stats.jsonl", [json.dumps({**json.loads(st[0]), "rows_sha256": "0"}), *st[1:]])):
                (d / name).write_text("\n".join(x) + "\n", newline="\n")
                with self.subTest(name), self.assertRaises(RuntimeError):
                    B.load(d, rows)
                (d / name).write_text(good[name], newline="\n")
            B.load(d, rows)

    def test_child_failure_is_not_retried(self):
        rows = [r for r in B.samples() if r[1] == "NULL"][:2]
        with tempfile.TemporaryDirectory() as t, mock.patch.object(B, "seed", lambda *a: 5):
            with self.assertRaises(RuntimeError):
                B.draw(Path(t), rows, "", dict(os.environ), fake=True)
            self.assertEqual(len((Path(t) / "journal.jsonl").read_text().splitlines()), 1)

    def test_child_refuses_without_this_freeze(self):
        rows = [r for r in B.samples() if r[1] == "NULL"][:1]
        env = {k: v for k, v in os.environ.items() if k != "ADAPT2_APPROVED"}
        with tempfile.TemporaryDirectory() as t, self.assertRaises((RuntimeError, OSError)):
            B.draw(Path(t), rows, "x" * 64, env)                        # no approval in the environment: no row is drawn

    def test_end_to_end(self):
        """Scoring, fits, checks and tables on random bits for every group, with the bank as the catalogue."""
        rows = [(f"CAL-{i}", "CAL", BANK[i % 4][2], BANK[i % 4][3], 0.94, 0.01) for i in range(110)]
        rows += [(f"IN-{i}", "IN", BANK[i % 4][2], BANK[i % 4][3], 0.98, (0.008, 0.01, 0.013)[i % 3]) for i in range(6)]
        for g in ("OUT5", "OUT4"):
            rows += [(f"{g}-{i}", g, (1, 2, 3, 4), frozenset([(0, 0)]), 1.03, (0.008, 0.01, 0.013)[i % 3]) for i in range(3)]
        rows += [("NULL-0", "NULL", None, None, 1.03, 0.01)]
        rng = np.random.default_rng(2)
        pr, data = A2.pairs(), {}
        for r in rows:
            data[r[0], "pre"] = [FT.sums(rng.random((500, 120)) < 0.03, pr)]
            x = rng.random((4000, 120)) < 0.03
            data[r[0], "post"] = [FT.sums(x[:2000], pr), FT.sums(x, pr)]
            if r[1] == "IN":                                           # exact model statistics: named as a bank class
                mu = Q.model_mean(A1.base_at(R.features("F1"), r[4]), Q.burst_signs(r[3], R.features("F1")), r[5])
                data[r[0], "post"] = [n * (1 - mu) / 2 for n in (2000, 4000)]
        rl = rules()
        res = A2.score_all(rows, data, rl, A2.Carry(), BANK)
        s4 = {f: B.design4_signs(R.features(f))[:5] for f in A2.FAMS}
        B.add_fits(res, data, rl, BANK, s4)
        self.assertTrue(all(e["F1/L1"][0] == BANK.index(next(b for b in BANK if b[3] == e_[3])) for e, e_ in zip(res, rows) if e["group"] == "IN"))
        B.check_fits(res, data, rl, BANK, np.random.default_rng(3))
        bad = copy.deepcopy(res)
        for e in bad:
            e["F1/L1/T"][0] *= 1 + 1e-7
        with self.assertRaises(RuntimeError):
            B.check_fits(bad, data, rl, BANK, np.random.default_rng(3))
        real = B.Fit.values                                            # two faults that the run's own check must catch
        for fn in (lambda self, b, Z, qs=B.QC: real(self, b, Z, qs)[::-1][:1], lambda self, b, Z, qs=B.QC: real(self, None, Z)):
            with mock.patch.object(B.Fit, "values", fn):
                r2 = copy.deepcopy(res)
                B.add_fits(r2, data, rl, BANK, s4)
            with self.assertRaises(RuntimeError):
                B.check_fits(r2, data, rl, BANK, np.random.default_rng(3), only=[i for i, e in enumerate(rows) if e[1] == "IN"])
        t = B.table(res)
        json.dumps([res, t, B.reading(t)], default=float)

    def test_broken_versions_fail(self):
        rv, rs, ra = B.Fit.values, B.smallest, B.accepted
        cases = (("OFF covariance for own", B.Fit, "values", lambda self, b, Z, qs=B.QC: np.repeat(self.off(Z), 13, axis=0), check_values),
                 ("one q dropped", B.Fit, "values", lambda self, b, Z, qs=B.QC: rv(self, b, Z, qs)[1:] if b is not None else rv(self, b, Z), check_values),
                 ("max for min", B, "smallest", lambda v: rs(-v), check_smallest),
                 ("rejected still accepted", B, "accepted", lambda e, k, r, t: True, check_table),
                 ("strict threshold", B, "accepted", lambda e, k, r, t: ra(e, k, r, {a: b - 1e-9 for a, b in t.items()}), check_table),
                 ("R0 score used for R1", B, "accepted", lambda e, k, r, t: ra(e, k, "R0", t), check_table),
                 ("R2 ignores templates", B, "accepted", lambda e, k, r, t: ra(e, k, "R1", t), check_r2))
        for nm, obj, attr, fn, chk in cases:
            chk()
            with self.subTest(nm), mock.patch.object(obj, attr, fn), self.assertRaises(AssertionError):
                chk()

    def test_source(self):
        for p in PKG.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                b = p.read_bytes()
                self.assertNotIn(b"\r\n", b, p.name)
                for bad in (b"C:" + b"\\Users", b"LEN" + b"OVO"):
                    self.assertNotIn(bad, b, p.name)


if __name__ == "__main__":
    unittest.main()
