"""FB3 stage 2 (plan section 4): fidelity on historical seeds. NEEDS THE OWNER'S APPROVAL TO RUN (Stim sampling).

  python -B fidelity_fb3.py --fb2-archives <folder> --db6-archives <folder>

Three episodes, each in its own spawned process, with the seeds and parameters of the reference run in place of FB3's,
through the run's own path as far as it exists before a freeze:
  - the plan layout (fb3_study.plan), the sampler (sampler_from), decode and the ORACLE reference (reference_from);
  - the runner's episode loop (study_p2.run_steps: lags, View, trace checks);
  - the controller in its own process, over the run's protocol (step_child.serve, started as fidelity_step.py through
    an IsolatedStep), so the identification process is started from the step process as in the run.
  Not covered (no freeze yet): the guard, the broker, the ledger and the step process's environment checks.
  FB2 dev RX_e1   FB2_SEEDS.json; compared with outputs/qshift_fb2/results/dev/records/RX_e1.json
  DB6 dev BB_e0   DB6_SEEDS.json; compared with outputs/qshift_decoder_bank_v6/results/dev/records/BB_e0.json
  DB6 dev U_e0    as BB_e0; it must use an identification (as FB2's fidelity)

F03: each check names its arms. FB2 RX_e1 compares every FIDELITY_ARMS arm; DB6's records hold no ID arms, so the DB6
episodes compare FIDELITY_ARMS minus ID_ARMS. The check asserts that exact coverage. Per scored block and arm:
  - the key equals the record's (A_nominal: FB3 records "plain:nominal", FB2 has no key for it; not compared);
  - the error count equals the record's, and the packed error bits equal the reference archive's array;
plus: every partition seed equals the record's; alarms, the alarm block and L equal FB2's; the identification log
equals FB2's (RX_e1); the independent reconstruction (fb3_reconstruct) passes on the trace.

The archive folders are local (archives are not committed); each archive is bound to its committed record by SHA-256.
Every repository file the episodes open or import is traced; freeze_fb3.py freezes them. Write once."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
REPO = OUT.parent
WORK = ROOT / "work"
RESULT = ROOT / "FIDELITY_FB3.json"
EPISODES = (("fb2", "RX", 1), ("db6", "BB", 0), ("db6", "U", 0))
REFS = {"fb2": OUT / "qshift_fb2" / "results" / "dev" / "records",
        "db6": OUT / "qshift_decoder_bank_v6" / "results" / "dev" / "records"}
REQUIRE_ID = {("db6", "U", 0)}


def arms_for(mode):
    import fb3_config as C
    return list(C.FIDELITY_ARMS) if mode == "fb2" else [a for a in C.FIDELITY_ARMS if a not in C.ID_ARMS]


def setup(mode, s, e):
    """-> (params, seed(partition key)) of the reference run. The truth is fb3_study.truth_of(params, s), as in the run
    (fb3_config.block_state hands the DB6 schedules to DB6's block_state)."""
    import fb3_config as C
    if mode == "fb2":
        sd = json.loads((OUT / "qshift_fb2" / "FB2_SEEDS.json").read_text(encoding="utf-8"))["seeds"]
        return C.episode_params(s, e, int(sd[f"fb2:params:{s}:e{e}"])), (lambda k: int(sd[f"fb2:{s}:e{e}:{k}"]))
    if mode == "db6":
        C6 = C.C6
        sd = json.loads((C.DB6 / "DB6_SEEDS.json").read_text(encoding="utf-8"))["seeds"]
        return C6.episode_params(s, e, int(sd[f"db6:params:{s}:e{e}"])),             (lambda k: int(sd[C6.block_key(s, e, int(k[1:3]), k[4:])]))
    raise ValueError(mode)


def fidelity_step(job, plan, trace_path):
    """An IsolatedStep whose process is fidelity_step.py (step_child.serve with fb3_study.step)."""
    import subprocess

    import broker as BR
    import study_p2 as SP

    class FidelityStep(SP.IsolatedStep):
        def __init__(self):
            self.BR, self.sent = BR, set()
            self.p = subprocess.Popen([sys.executable, "-B", str(ROOT / "fidelity_step.py"), str(trace_path)],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=ROOT)
            self._call({"op": "init", "job": job, "index": {e["key"]: [e["block"], e["role"]] for e in plan}})
    return FidelityStep()


def run_episode(mode, s, e):
    """-> {"trace", "errors": {b..: {arm: n}}, "bits": {bTT_arm: packed}, "seeds", "seconds"}."""
    import fb3_config as C
    import fb3_study as S
    import study_p2 as SP
    prm, seed = setup(mode, s, e)
    job = f"{s}_e{e}"
    ctx = {"replay": S.REPLAY, "arms": list(C.FB3_ARMS)}
    plan = S.plan(None, job)
    sampler, reference = S.sampler_from(lambda j: prm), S.reference_from(lambda j: prm)
    labels, seeds, errors, bits = {}, {}, {}, {}

    def rows(ent):
        seeds[ent["key"]] = seed(ent["key"])
        got = sampler(None, job, {**ent, "seed": seeds[ent["key"]]})
        if ent["role"] == "detector_only":
            return got, None
        x, y = got
        if ent["role"] == "evaluation":
            labels[ent["key"]] = np.asarray(y, bool).reshape(-1)
        return x, (y if ent["role"] == "calibration" else None)

    def emit(key, arm, pred):
        err = pred != labels[key]
        errors.setdefault(key[:3], {})[arm] = int(err.sum())
        bits[f"{key[:3]}_{arm}"] = np.packbits(err)

    t0 = time.perf_counter()
    WORK.mkdir(exist_ok=True)
    tpath = WORK / f"fidelity_step_{mode}_{job}.json"
    step = fidelity_step(job, plan, tpath)
    try:
        trace = SP.run_steps(ctx, job, plan, step, S.decode, rows, emit, reference)
    finally:
        step.close()
    return {"trace": trace, "errors": errors, "bits": bits, "seeds": seeds, "seconds": round(time.perf_counter() - t0, 1),
            "step_inputs": json.loads(tpath.read_text(encoding="utf-8"))}


def compare(mode, s, e, mine, ref, ref_bits, truth):
    """-> {check: bool} (with "pass")."""
    import fb3_config as C
    import fb3_reconstruct as RC
    arms = arms_for(mode)
    scored = {it["block"]: it for it in mine["trace"] if it["block"] >= C.WINDOW}
    rb = {b["block"]: b for b in ref["blocks"]}
    d = {"coverage": set(arms) <= set(ref["arms"]) and set(arms) <= set(C.FB3_ARMS) and
         (mode != "fb2" or set(arms) == set(C.FIDELITY_ARMS)),
         "blocks": sorted(scored) == sorted(rb) == list(C.SCORED),
         "seeds": {k: v for k, v in mine["seeds"].items()} == {k: v for k, v in ref["seeds"].items() if k in mine["seeds"]}
         and set(ref["seeds"]) >= set(mine["seeds"])}
    if not d["blocks"]:
        return {**d, "pass": False}
    d["keys"] = all(scored[t]["actions"][a] == rb[t]["keys"][a] for t in rb for a in arms if a != "A_nominal")
    d["errors"] = all(mine["errors"][f"b{t:02d}"][a] == rb[t]["errors"][a] for t in rb for a in arms)
    d["archive_bits"] = all(np.array_equal(mine["bits"][f"b{t:02d}_{a}"], ref_bits[f"b{t:02d}_{a}"]) for t in rb for a in arms)
    d["reconstruction"] = RC.check_episode(mine["trace"], truth, C.BLOCKS, C.WINDOW, C.FB3_ARMS, C.PLAIN_NOMINAL) == []
    if mode == "fb2":
        d["alarms"] = all(scored[t]["output"]["alarm"] == rb[t]["alarm"] and scored[t]["output"]["L"] == rb[t]["L"] and
                          scored[t]["output"]["alarm_block"] == (-1 if rb[t]["fb1"]["alarm_block"] is None
                                                                 else rb[t]["fb1"]["alarm_block"]) for t in rb)
        log = [x for it in mine["trace"] for x in (json.loads(it["output"]["ident"]) if it["output"]["ident"] else [])]
        d["identifications"] = log == ref["fb1"]["identifications"]
    if (mode, s, e) in REQUIRE_ID:
        d["uses_an_identification"] = any(it["output"]["src_ID"] in ("id1", "id2", "held") for it in scored.values())
    d["pass"] = all(d.values())
    return d


def traced(args):
    """One episode in this (spawned) process, with every repository file it opens or imports."""
    mode, s, e = args
    seen = set()

    def hook(ev, a):
        if ev == "open" and a and isinstance(a[0], (str, Path)):
            try:
                p = Path(a[0]).resolve()
            except (OSError, ValueError):
                return
            if p.is_relative_to(REPO) and not p.is_relative_to(WORK.resolve()):
                seen.add(p)

    sys.addaudithook(hook)
    sys.path.insert(0, str(ROOT))
    for r in ("qshift_p1_launcher", "qshift_v11_p0_hotfix", "qshift_decoder_bank_v11", "qshift_decoder_bank_v8"):
        sys.path.append(str(OUT / r))
    mine = run_episode(mode, s, e)
    mods = {Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
    seen |= {p for p in mods if p.is_relative_to(REPO) and p.suffix == ".py"}
    files = sorted({p.relative_to(REPO).as_posix() for p in seen if p.is_file() and p.suffix != ".pyc"} |
                   set(mine.pop("step_inputs")))
    return mine, files


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fb2-archives", required=True)
    ap.add_argument("--db6-archives", required=True)
    x = ap.parse_args(argv)
    if RESULT.exists():
        raise SystemExit(f"{RESULT.name} exists")
    folders = {"fb2": Path(x.fb2_archives), "db6": Path(x.db6_archives)}
    refs, ref_bits = {}, {}
    for mode, s, e in EPISODES:                                   # bind every archive before any sampling
        ref = json.loads((REFS[mode] / f"{s}_e{e}.json").read_text(encoding="utf-8"))
        arc = folders[mode] / Path(ref["archive"]).name
        if hashlib.sha256(arc.read_bytes()).hexdigest() != ref["archive_sha256"]:
            raise SystemExit(f"{arc} is not the {mode} archive of {s}_e{e}")
        refs[(mode, s, e)], ref_bits[(mode, s, e)] = ref, dict(np.load(arc))
    with get_context("spawn").Pool(len(EPISODES)) as pool:
        got = pool.map(traced, EPISODES)
    sys.path.insert(0, str(ROOT))
    res, inputs = {"episodes": {}}, set()
    for (mode, s, e), (mine, files) in zip(EPISODES, got):
        inputs |= set(files)
        import fb3_study as S
        truth = S.truth_of(setup(mode, s, e)[0], s)
        d = compare(mode, s, e, mine, refs[(mode, s, e)], ref_bits[(mode, s, e)], truth)
        res["episodes"][f"{mode.upper()} dev {s}_e{e}"] = {**{k: bool(v) for k, v in d.items()}, "arms": arms_for(mode),
                                                          "reference_archive_sha256": refs[(mode, s, e)]["archive_sha256"],
                                                          "seconds": mine["seconds"]}
    res["traced_inputs"] = sorted(inputs)
    res["all_pass"] = all(v["pass"] for v in res["episodes"].values())
    res["label"] = "development fidelity; Claude's own work, not independently reviewed"
    import studykit as SK
    SK.write_once_json(RESULT, res)
    print(json.dumps({k: v for k, v in res.items() if k != "traced_inputs"}, indent=1), len(inputs), "inputs traced")


if __name__ == "__main__":
    main()
