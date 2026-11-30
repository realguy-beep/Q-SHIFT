"""Check-removal (mutation) runs for the P1 launcher: does a test fail when a check is taken out?

For every mutant: copy this package and the three packages it imports into a new temporary tree, change one check in
the copy (never in the repository), run the tests named for it from the copy, and record whether they failed
("killed") or passed ("survived"). A survivor means no listed test depends on that check alone.

  python -B tests/mutation.py <output json> [mutant id ...]

Kinds of change: "off" turns the first need(/_need( call on the line holding `at` into a no-op; "sub" replaces the
text `at` by `new`; "ret" makes the function whose def line is `at` return `new` at once. Each `at` must occur once."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
OUT = PKG.parent
TREE = ("qshift_p1_launcher", "qshift_v11_p0_hotfix", "qshift_decoder_bank_v11", "qshift_decoder_bank_v8")
LT = "tests.test_launcher."
U = LT + "UnitTests"
NOOP = "(lambda *a, **k: None)("

M = [  # id, file, kind, at, new, tests
    ("interpreter_flags", "envcheck.py", "ret", "def interpreter_problems(flags=None, prefix=None):", "[]",
     [LT + "LauncherTests.test_02_flags_required"]),
    ("stale_bytecode", "envcheck.py", "ret", "def stale_bytecode(repo, files):", "[]",
     [LT + "LauncherTests.test_03_stale_bytecode_refused"]),
    ("module_origins", "envcheck.py", "ret", "def origin_problems(repo, files, dists, modules=None):", "[]",
     [LT + "LauncherTests.test_06_foreign_module_stops_before_first_draw",
      LT + "LauncherTests.test_08_unfrozen_dependency_version_refused"]),
    ("preflight", "study_p1.py", "sub", 'return [f"{k}: {v}" for k, v in sorted(rep.items()) if v != "ok"]', "return []",
     [LT + "LauncherTests.test_04_preflight_failure_refused"]),
    ("entry_frozen", "study_p1.py", "off", 'f"entry {role}: module is not frozen")', None,
     [LT + "LauncherTests.test_05_unfrozen_entry_refused"]),
    ("learned_key_rule", "study_p1.py", "off", 'need(fz["learned_key_rule"] in LEARNED_KEY_RULES', None,
     [LT + "LauncherTests.test_07_learned_key_rule_must_be_declared"]),
    ("pre_draw_env_check", "study_p1.py", "sub", "    def sampling_intent():\n        worker_check(ctx)\n",
     "    def sampling_intent():\n", [LT + "LauncherTests.test_06_foreign_module_stops_before_first_draw"]),
    ("ledger_admission", "ledger.py", "off", "need(names == {", None, [LT + "LauncherTests.test_01_success_and_admission"]),
    ("attempt_claim", "ledger.py", "sub", 'raise AttemptRefused(f"this seed inventory was already launched: {prev}") from None',
     "pass", [LT + "LedgerTests.test_09_second_attempt_refused_whatever_the_folder", U]),
    ("attempt_outer", "study_p1.py", "off", 'need(not (d / "ATTEMPT.json").exists()', None,
     [LT + "LedgerTests.test_09_second_attempt_refused_whatever_the_folder"]),
    ("drawn_twice", "ledger.py", "off", "drawn twice", None, [LT + "LedgerTests.test_10_seed_drawn_twice"]),
    ("returned_shape", "ledger.py", "off", "need(arrays and all(", None,
     [LT + "LedgerTests.test_11_wrong_shape_leaves_spent_seed"]),
    ("planned_key", "ledger.py", "off", "is not planned", None,
     [LT + "LedgerTests.test_12_unplanned_key_never_reaches_the_sampler"]),
    ("scorer_recount", "scorer.py", "off", 'errors, recount {n}")', None,
     [LT + "LedgerTests.test_13_recorded_errors_must_match_the_recount"]),
    ("every_arm", "evidence.py", "off", "arms predicted", None,
     [LT + "LedgerTests.test_14_every_arm_on_every_evaluation_partition"]),
    ("inside_guard", "guarded.py", "ret", "def inside_guard(ledger_d, lim):", "None",
     [LT + "GuardTests.test_15_unguarded_launch_refused_and_spends_nothing"]),
    ("guard_parent_pid", "guarded.py", "off", 'start.get("guard_pid") == os.getppid()', None,
     [LT + "GuardTests.test_15_unguarded_launch_refused_and_spends_nothing",
      LT + "GuardTests.test_16_guard_record_elsewhere_does_not_count", U]),
    ("guard_job_limits", "guarded.py", "off", "got == (FLAGS,", None,
     [LT + "GuardTests.test_15_unguarded_launch_refused_and_spends_nothing",
      LT + "GuardTests.test_16_guard_record_elsewhere_does_not_count", U]),
    ("guard_admission", "study_p1.py", "sub", 'guard = GD.accepted(d, b.freeze["limits"])', "guard = {}",
     [LT + "GuardTests.test_17_time_limit_mid_run", LT + "GuardTests.test_18_memory_limit_mid_run"]),
    ("frozen_limits", "guarded.py", "ret", "def check_limits(lim):", "None",
     [LT + "GuardTests.test_19_limits_must_be_frozen_and_whole"]),
    ("replay_equality", "replay.py", "off", 'need(False, f"replay differs', None,
     [LT + "ReplayTests.test_20_decision_using_evaluation_labels_does_not_replay",
      LT + "ReplayTests.test_24_recorded_decision_not_made"]),
    ("estimate_bounds", "replay.py", "off", "is outside its bounds", None,
     [LT + "ReplayTests.test_21_estimate_outside_its_bounds"]),
    ("finite_values", "replay.py", "off", "need(math.isfinite(v)", None,
     [LT + "ReplayTests.test_22_non_finite_value_refused_in_the_job"]),
    ("declared_decisions", "replay.py", "off", "is not declared", None, [LT + "ReplayTests.test_23_undeclared_decision"]),
    ("scorer_counts", "scorer.py", "off", "_need(k_rec ==", None,
     [LT + "ReplayTests.test_25_recorded_counts_must_be_the_archived_rows"]),
    ("decision_spec", "replay.py", "ret", "def check_decisions(spec):", "None", [U]),
    ("replay_rows_role", "replay.py", "off", "may not read the rows of", None, [U]),
    ("replay_labels_role", "replay.py", "off", "may not read the labels of", None, [U]),
    ("canonical_packing", "scorer.py", "off", "padding bits set", None, [U]),
]


def mutate(src, kind, at, new):
    if kind == "sub":
        assert src.count(at) == 1, at
        return src.replace(at, new)
    lines = src.split("\n")
    hit = [i for i, ln in enumerate(lines) if at in ln]
    assert len(hit) == 1, (at, hit)
    i = hit[0]
    if kind == "ret":
        j = i
        while not lines[j].rstrip().endswith(":"):          # the signature may span lines
            j += 1
        pad = " " * (len(lines[j + 1]) - len(lines[j + 1].lstrip()))
        lines.insert(j + 1, f"{pad}return {new}")
        return "\n".join(lines)
    # off: the call holding `at` may start on an earlier line
    for j in range(i, max(i - 4, -1), -1):
        for tok in ("_need(", "need("):
            k = lines[j].find(tok)
            if k >= 0 and (k == 0 or not (lines[j][k - 1].isalnum() or lines[j][k - 1] == "_")):
                lines[j] = lines[j][:k] + NOOP + lines[j][k + len(tok):]
                return "\n".join(lines)
    raise AssertionError(f"no need( call at {at}")


def run_one(m):
    mid, rel, kind, at, new, tests = m
    root = Path(tempfile.mkdtemp(prefix=f"p1m_{mid}_"))
    try:
        for t in TREE:
            shutil.copytree(OUT / t, root / "outputs" / t, ignore=shutil.ignore_patterns("__pycache__", "work", "results"))
        f = root / "outputs" / "qshift_p1_launcher" / rel
        f.write_text(mutate(f.read_text(encoding="utf-8"), kind, at, new), encoding="utf-8", newline="\n")
        t0 = time.monotonic()
        p = subprocess.run([sys.executable, "-B", "-m", "unittest", *tests], cwd=root / "outputs" / "qshift_p1_launcher",
                           capture_output=True, text=True, timeout=3600)
        tail = [ln for ln in p.stderr.splitlines() if ln.startswith(("FAIL:", "ERROR:", "AssertionError", "Ran ", "OK", "FAILED"))]
        return {"id": mid, "file": rel, "tests": [t.split(".")[-1] for t in tests],
                "result": "killed" if p.returncode else "survived", "seconds": round(time.monotonic() - t0), "tail": tail[:6]}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main(argv):
    dest, want = Path(argv[0]), set(argv[1:])
    todo = [m for m in M if not want or m[0] in want]
    for m in todo:                          # every change must apply before anything runs
        mutate((PKG / m[1]).read_text(encoding="utf-8"), m[2], m[3], m[4])
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(run_one, todo))
    doc = {"mutants": len(res), "killed": sum(r["result"] == "killed" for r in res),
           "survived": [r["id"] for r in res if r["result"] == "survived"], "results": res}
    dest.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: doc[k] for k in ("mutants", "killed", "survived")}))


if __name__ == "__main__":
    main(sys.argv[1:])
