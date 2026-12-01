"""Check-removal (mutation) run for the P3 runner (outputs/qshift_p3_runner, reviewed commit cd07d2dd4).

Claude's own check, not an independent review. For every mutant:
  - copy the P3 package and the four packages its tests import into a new temporary tree;
  - change one check in the copy (never in the repository);
  - run the tests named for it from the copy;
  - record whether they failed ("killed") or passed ("survived").
A survivor means no listed test depends on that check alone. Same method as the P1 mutation run
(outputs/qshift_p1_launcher/tests/mutation.py), with one more kind of change.

  python -B mutation_p3.py <output json> [--baseline] [--full | --new] [mutant id ...]
  python -B mutation_p3.py --scrub <result json ...>

Kinds of change:
  - "off": turns the first need(/_need( call on the line holding `at` into a no-op.
  - "sub": replaces the text `at` by `new`.
  - "ret": makes the function whose def line is `at` return `new` at once.
  - "subs": applies several (at, new) replacements in order (used to move a check later).
Each `at` must occur exactly once.

--baseline runs every selected test on an unchanged copy first; each must pass.
--full runs the whole of tests.test_runner for each mutant instead of its selected tests (used for survivors).
--new runs each mutant against the tests written for the survivors (tests/test_p3_survivors.py, copied next to P3's
tests in the temporary tree) instead of its selected tests; mutants with none are skipped."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
PKG = "qshift_p3_runner"
TREE = (PKG, "qshift_p1_launcher", "qshift_v11_p0_hotfix", "qshift_decoder_bank_v11", "qshift_decoder_bank_v8")
T = "tests.test_runner."
U, RUN, DRAW, BP, CTL = (T + c + "." for c in ("UnitTests", "RunTests", "DrawTests", "BoundPlanTests", "ControllerTests"))
NOOP = "(lambda *a, **k: None)("
NT = "tests.test_p3_survivors.SurvivorTests."
NEW = {  # survivor id -> the new tests written to kill it
    "view_not_a_copy": [NT + "test_view_rows_are_copies_not_the_store"],
    "prediction_not_copied": [NT + "test_emitted_prediction_is_not_the_decoders_array"],
    "entry_hash_after_import": [NT + "test_unfrozen_entry_module_is_never_imported"],
    "run_admission_scores": [NT + "test_run_admission_does_not_score"],
    "brokers_equal_jobs": [NT + "test_ledger_refuses_a_broker_for_no_job"],
    "evidence_bound_plan": [NT + "test_admission_refuses_a_bound_plan_that_is_not_the_frozen_one"],
    "record_plan_digest": [NT + "test_admission_refuses_a_record_from_another_plan"],
    **{m: [NT + "test_broker_start_checks_its_attempt_guard_and_job"]
       for m in ("broker_run_holds_attempt", "broker_guard_open", "broker_in_guard_job")},
}
GUARD_LINE = '    GD.inside_guard(guard_rec(d), fz["limits"])                 # before any study module is imported or called\n'
ADMIT_GUARD = '    GD.inside_guard(rec, fz["limits"])                           # before any study module is imported or called\n'

M = [  # id, finding, file, kind, at, new, tests
    # --- B1 / P1-01: the broker draws only the plan bound to the attempt
    ("broker_replans", "B1", "broker.py", "sub", "Broker(d, run_id, job, plans[job],", "Broker(d, run_id, job, S.full_plan(ctx, job),",
     [BP + "test_14_broker_draws_only_the_bound_plan"]),
    ("attempt_plan_digest", "B1", "ledger2.py", "off", "the bound plan differs from the attempt's", None,
     [U + "test_bound_plan_and_one_broker_per_episode", BP + "test_14_broker_draws_only_the_bound_plan"]),
    ("worker_plan_digest", "B1", "study_p2.py", "off", "the bound plan differs from the run's", None,
     [U + "test_bound_plan_and_one_broker_per_episode", BP + "test_14_broker_draws_only_the_bound_plan"]),
    ("broker_manifest_plan", "B1", "study_p2.py", "off", "the broker drew from another plan", None,
     [BP + "test_14_broker_draws_only_the_bound_plan"]),
    ("evidence_bound_plan", "B1", "study_p2.py", "off", "the bound plan differs from the frozen plan function's", None,
     [RUN + "test_01_success_admission_and_scores", BP + "test_14_broker_draws_only_the_bound_plan"]),
    ("record_plan_digest", "B1", "study_p2.py", "off", "the record's plan is not the bound one", None,
     [RUN + "test_01_success_admission_and_scores", U + "test_scorer_catches_equal_count_and_archive_edits"]),
    ("plan_deterministic", "B1", "study_p2.py", "off", "plan: the plan function is not deterministic", None,
     [DRAW + "test_05_plan_must_use_the_book_exactly_once"]),
    ("one_broker_per_episode", "B1", "ledger2.py", "sub",
     'raise AttemptRefused(f"{job}: a broker was already started for this episode") from None', "pass",
     [U + "test_bound_plan_and_one_broker_per_episode"]),
    ("brokers_equal_jobs", "B1", "ledger2.py", "off", "ledger: brokers started differ from the jobs", None,
     [U + "test_bound_plan_and_one_broker_per_episode", RUN + "test_01_success_admission_and_scores"]),
    ("broker_run_holds_attempt", "B1", "broker.py", "off", "broker: this run does not hold the attempt", None,
     [U + "test_bound_plan_and_one_broker_per_episode", U + "test_broker_protocol"]),
    ("broker_guard_open", "B1", "broker.py", "off", "broker: the run guard is not open", None,
     [U + "test_bound_plan_and_one_broker_per_episode", U + "test_broker_protocol"]),
    ("broker_in_guard_job", "B1", "broker.py", "off", "broker: not inside the run guard's job", None,
     [U + "test_bound_plan_and_one_broker_per_episode", U + "test_broker_protocol"]),
    # --- B2 / P1-07: a step sees only the partitions visible at t
    ("view_ignores_lags", "B2", "study_p2.py", "sub", 'if r != "evaluation" and u <= t - lags[r]}', 'if r != "evaluation"}',
     [U + "test_view_visibility", U + "test_step_sees_nothing_outside_its_lags",
      CTL + "test_08_current_block_calibration_is_not_visible"]),
    ("view_writeable", "B2", "study_p2.py", "sub", "a.flags.writeable = False", "pass",
     [U + "test_view_visibility", U + "test_step_sees_nothing_outside_its_lags"]),
    ("view_not_a_copy", "B2", "study_p2.py", "sub", "a = np.array(a, copy=True)", "a = np.asarray(a)",
     [U + "test_view_visibility", U + "test_step_sees_nothing_outside_its_lags"]),
    ("eval_listed_first", "B2", "study_p2.py", "off", "comes before its other partitions", None,
     [DRAW + "test_05_plan_must_use_the_book_exactly_once"]),
    ("view_evaluation_refusal", "B2", "study_p2.py", "off", 'f"step {self.t}: {key} is not available to the controller")', None,
     [U + "test_view_visibility", CTL + "test_09_evaluation_partitions_are_not_available"]),
    ("view_labels_calibration_only", "B2", "study_p2.py", "off", "has no labels for the controller", None,
     [U + "test_view_visibility"]),
    # --- B3 / P1-09: every decoder call gets pristine rows
    ("decoders_share_rows", "B3", "study_p2.py", "sub", 'decode_fn(ctx, item["actions"][arm], det.copy())',
     'decode_fn(ctx, item["actions"][arm], det)',
     [BP + "test_15_each_decoder_gets_pristine_rows", U + "test_each_decoder_call_gets_pristine_rows"]),
    ("prediction_not_copied", "B3", "study_p2.py", "sub", 'emit(e["key"], arm, pred.copy())', 'emit(e["key"], arm, pred)',
     [BP + "test_15_each_decoder_gets_pristine_rows", U + "test_each_decoder_call_gets_pristine_rows"]),
    # --- other findings
    ("p1_intents_not_screened", "P1-03", "ledger2.py", "sub",
     'seen |= {p.name[:-len(".intent")] for p in s.iterdir() if p.name.endswith(".intent")}', "pass",
     [U + "test_claim_screens_p1_intents", DRAW + "test_07_seed_spent_by_another_inventory"]),
    ("launch_guard_after_study_code", "P1-05", "study_p2.py", "subs",
     [(GUARD_LINE, ""), ('    need(bad == [], f"preflight: {bad}")\n', '    need(bad == [], f"preflight: {bad}")\n' + GUARD_LINE)], None,
     [RUN + "test_02_inner_commands_refuse_without_the_guard"]),
    ("admit_guard_after_study_code", "P1-05", "study_p2.py", "subs",
     [(ADMIT_GUARD, ""), ('    need(b.freeze == fz, "the freeze changed")\n    g = GD.accepted(',
                          '    need(b.freeze == fz, "the freeze changed")\n' + ADMIT_GUARD + '    g = GD.accepted(')], None,
     [RUN + "test_02_inner_commands_refuse_without_the_guard"]),
    ("temp_outside_guard_record", "P1-05", "guarded2.py", "sub", 'env = {**os.environ, "TEMP": tmp, "TMP": tmp}',
     "env = dict(os.environ)", [RUN + "test_01_success_admission_and_scores"]),
    ("entry_hash_after_import", "P1-06", "study_p2.py", "sub",
     "    origin = _frozen_origin(context, role, spec.origin)\n    m = importlib.import_module(mod)\n",
     "    m = importlib.import_module(mod)\n    origin = _frozen_origin(context, role, spec.origin)\n",
     [U + "test_source", RUN + "test_02_inner_commands_refuse_without_the_guard"]),
    ("run_admission_scores", "P1-02", "study_p2.py", "sub", "check_evidence(b, body, episodes, d))",
     "check_evidence(b, body, episodes, d, score=True))", [RUN + "test_01_success_admission_and_scores"]),
    ("bind_json_ignored", "P1-10", "guarded2.py", "off", "guard: BIND.json differs from the record's binding", None,
     [RUN + "test_01_success_admission_and_scores"]),
    ("scorer_prediction_manifest", "P1-09", "scorer2.py", "off", "prediction digests differ from the manifest", None,
     [U + "test_scorer_catches_equal_count_and_archive_edits"]),
    ("scorer_label_manifest", "P1-09", "scorer2.py", "off", "the label file differs from the manifest", None,
     [U + "test_scorer_catches_equal_count_and_archive_edits"]),
    ("scorer_calls_digest", "P1-09", "scorer2.py", "off", '_need(set(rec["seeds"]) == set(roles) and _calls_digest(', None,
     [U + "test_scorer_catches_equal_count_and_archive_edits"]),
]


def mutate(src, kind, at, new):
    if kind == "subs":
        for a, n in at:
            src = mutate(src, "sub", a, n)
        return src
    if kind == "sub":
        assert src.count(at) == 1, at
        return src.replace(at, new)
    lines = src.split("\n")
    hit = [i for i, ln in enumerate(lines) if at in ln]
    assert len(hit) == 1, (at, hit)
    i = hit[0]
    if kind == "ret":
        j = i
        while not lines[j].rstrip().endswith(":"):
            j += 1
        pad = " " * (len(lines[j + 1]) - len(lines[j + 1].lstrip()))
        lines.insert(j + 1, f"{pad}return {new}")
        return "\n".join(lines)
    for j in range(i, max(i - 4, -1), -1):           # off: the call holding `at` may start on an earlier line
        for tok in ("_need(", "need("):
            k = lines[j].find(tok)
            if k >= 0 and (k == 0 or not (lines[j][k - 1].isalnum() or lines[j][k - 1] == "_")):
                lines[j] = lines[j][:k] + NOOP + lines[j][k + len(tok):]
                return "\n".join(lines)
    raise AssertionError(f"no need( call at {at}")


def tree(prefix):
    root = Path(tempfile.mkdtemp(prefix=prefix))
    for t in TREE:
        shutil.copytree(OUT / t, root / "outputs" / t, ignore=shutil.ignore_patterns("__pycache__", "work", "results"))
    shutil.copy2(HERE / "tests" / "test_p3_survivors.py", root / "outputs" / PKG / "tests" / "test_p3_survivors.py")
    return root


def clean(line):
    """Test output with local absolute paths replaced (the repository is public), cut to 600 characters."""
    line = re.sub(r"[A-Za-z]:(?:\\\\|\\)Users(?:\\\\|\\)[^\\\s'\"]+", "<home>", line)
    return line if len(line) <= 600 else line[:600] + " ..."


def scrub(files):
    for f in map(Path, files):
        doc = json.loads(f.read_text(encoding="utf-8"))
        for r in doc.get("results", []) + [doc.get("baseline", {})]:
            if "tail" in r:
                r["tail"] = [clean(t) for t in r["tail"]]
        f.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")


def run_tests(root, tests):
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, "-B", "-m", "unittest", *tests], cwd=root / "outputs" / PKG,
                       capture_output=True, text=True, timeout=4 * 3600)
    tail = [ln for ln in p.stderr.splitlines() if ln.startswith(("FAIL:", "ERROR:", "AssertionError", "strict.Invalid",
                                                                 "Ran ", "OK", "FAILED"))]
    return p.returncode, round(time.monotonic() - t0), [clean(t) for t in tail[:8]]


def run_one(m, full, newt=False):
    mid, finding, rel, kind, at, new, tests = m
    tests = NEW[mid] if newt else [T[:-1]] if full else tests
    root = tree(f"p3m_{mid}_")
    try:
        f = root / "outputs" / PKG / rel
        f.write_text(mutate(f.read_text(encoding="utf-8"), kind, at, new), encoding="utf-8", newline="\n")
        rc, sec, tail = run_tests(root, tests)
        return {"id": mid, "finding": finding, "file": rel, "tests": [t.split(".")[-1] for t in tests],
                "result": "killed" if rc else "survived", "seconds": sec, "tail": tail}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def baseline(tests):
    root = tree("p3m_baseline_")
    try:
        rc, sec, tail = run_tests(root, tests)
        return {"tests": len(tests), "exit_code": rc, "seconds": sec, "tail": tail}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main(argv):
    if argv[0] == "--scrub":                          # redact local paths in result files written before clean()
        return scrub(argv[1:])
    dest = Path(argv[0])
    flags = {a for a in argv[1:] if a.startswith("--")}
    want = {a for a in argv[1:] if not a.startswith("--")}
    todo = [m for m in M if (not want or m[0] in want) and ("--new" not in flags or m[0] in NEW)]
    for m in todo:                                    # every change must apply before anything runs
        mutate((OUT / PKG / m[2]).read_text(encoding="utf-8"), m[3], m[4], m[5])
    doc = {"package": f"outputs/{PKG}", "python": sys.version.split()[0], "label": "Claude's own check, not independent"}
    if "--baseline" in flags:
        sel = sorted({t for m in todo for t in (NEW[m[0]] if "--new" in flags else m[6])})
        doc["baseline"] = baseline(sel)
        print(json.dumps({"baseline": doc["baseline"]}), flush=True)
        if doc["baseline"]["exit_code"] != 0:
            dest.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
            raise SystemExit("baseline failed: unchanged code does not pass the selected tests")
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda m: run_one(m, "--full" in flags, "--new" in flags), todo))
    mode = "new survivor tests" if "--new" in flags else "full test_runner" if "--full" in flags else "selected tests"
    doc.update({"mode": mode, "mutants": len(res),
                "killed": sum(r["result"] == "killed" for r in res),
                "survived": [r["id"] for r in res if r["result"] == "survived"], "results": res})
    dest.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: doc[k] for k in ("mutants", "killed", "survived")}))


if __name__ == "__main__":
    main(sys.argv[1:])
