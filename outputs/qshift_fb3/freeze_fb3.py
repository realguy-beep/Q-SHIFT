"""FB3 stage 3: write FB3_FREEZE.json for the P3 runner (study_p2.make_freeze). Run from a clean checkout of the commit
that holds FB3_SEEDS.json and FB3_PARAMS.json; then commit the freeze directly above it. No sampling.

  python -B -E -s outputs/qshift_fb3/freeze_fb3.py <code head>

The import roots and frozen files are discovered, not listed by hand: a child process imports every module the runner,
the step process and the FB3 study can load (the lazy imports of fb3_study included), builds the controller and two
decoders (no sampling), and reports each repository folder on its sys.path, each repository module it loaded and each
repository data file it opened. A second child starts with exactly those roots, as launch_p2.setup does, and must load
every module from the same file; otherwise the freeze is refused (the chain has two modules named `contract`).

Discovery cannot reach the imports and files the controller loads only on data (the identification, the estimators),
so the freeze also takes:
  - every repository file the stage 2 fidelity episodes opened or imported (FIDELITY_FB3.json "traced_inputs"; the
    freeze is refused unless every fidelity check passed);
  - the identification process's inputs (the controller's FB2 Ident starts outputs/qshift_fb2/ident_child.py, which
    imports ADAPT3 stage B's frozen code from its own path): ident_child.py, ADAPT3B_FREEZE.json's files, that freeze
    and its committed thresholds. These are hash-checked at bind with every other frozen file; that process's own
    imports are not origin-checked (a declared limit).
Every frozen path is refused if its name looks sealed."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent
REL = "outputs/qshift_fb3"
FREEZE = f"{REL}/FB3_FREEZE_A2.json"      # attempt 2; FB3_FREEZE.json (attempt 1) hit the memory limit
RUNNER_ROOTS = [REL, "outputs/qshift_p1_launcher", "outputs/qshift_v11_p0_hotfix", "outputs/qshift_decoder_bank_v11",
                "outputs/qshift_decoder_bank_v8"]
RUNNER_MODULES = ["study_p2", "broker", "scorer2", "guard_p2", "guarded2", "ledger2", "launch_p2", "step_child",
                  "lifecycle11p0", "strict", "runkit", "envcheck"]
STUDY_MODULES = ["fb3_study", "fb3_analyze", "fb3_reconstruct", "db_core", "db2_core", "db4_core", "fb2_core",
                 "mm_contract", "ad2", "ad3", "brt", "re1", "db8_run", "outputs.qshift_correlated_decoder_v1_4.model_v14"]
ROLES = ("plan", "sampler", "step", "decode", "preflight", "seed_keys", "episodes", "admit", "reference")
TRAINING = "outputs/qshift_decoder_bank_v1/TRAINING.json"
DATA = [f"{REL}/SELECTION_FB3.json", f"{REL}/FB3_SEEDS_A2.json", f"{REL}/FB3_PARAMS_A2.json", f"{REL}/FB3_IDENTITY.json"]
MB, GB = 1 << 20, 1 << 30
# 12-15 h run at 6 workers (FB2: 12.5 h); the admission's full replay is about as long and runs under its own guard.
LIMITS = {"seconds": 48 * 3600, "memory": 20 * GB, "disk": 20 * GB, "free": 10 * GB}
WORKERS = 4      # attempt 2: the job limit counts committed memory, ~2.3-3.3 GiB per worker (numpy commits ~0.5 GiB per process)
FIDELITY = f"{REL}/FIDELITY_FB3.json"
SEAL_MARKERS = ("seal", "SEALED", "HIDDEN", "R" "6_")             # db8_run.SEAL_MARKERS
PY = [sys.executable, "-B", "-E", "-s"]

_CHILD = r"""
import json, sys
from pathlib import Path
repo, roots, fixed = Path(sys.argv[1]).resolve(), json.loads(sys.argv[2]), sys.argv[3] == "1"
inst = {Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()}
keep = [e for e in sys.path if e and any(Path(e).resolve() == r or Path(e).resolve().is_relative_to(r) for r in inst)
        and not Path(e).resolve().is_relative_to(repo)]
sys.path[:] = [str((repo / r).resolve()) for r in roots] + keep
opened = set()
def hook(ev, args):
    if ev == "open" and isinstance(args[0], str):
        p = Path(args[0]).resolve()
        if p.is_relative_to(repo) and p.suffix != ".pyc" and p.is_file():
            opened.add(p.relative_to(repo).as_posix())
sys.addaudithook(hook)
import importlib
for m in json.loads(sys.argv[4]):
    importlib.import_module(m)
import fb3_config as C, fb3_study as S
S.Controller()
for k in ("bank:A", C.PLAIN_NOMINAL):
    S._decoder(k)
    S.key_identity(k)
out_roots = []
for e in sys.path:
    p = Path(e).resolve() if e else None
    if p is not None and p.is_relative_to(repo):
        r = p.relative_to(repo).as_posix() or "."
        if r not in out_roots:
            out_roots.append(r)
mods = {}
for name, m in sorted(sys.modules.items()):
    f = getattr(m, "__file__", None)
    if f and Path(f).resolve().is_relative_to(repo):
        mods[name] = Path(f).resolve().relative_to(repo).as_posix()
sys.stdout.write(json.dumps({"roots": out_roots, "modules": mods, "opened": sorted(opened)}))
"""


def _child(repo, roots):
    r = subprocess.run(PY + ["-c", _CHILD, str(repo), json.dumps(roots), "1", json.dumps(RUNNER_MODULES + STUDY_MODULES)],
                       capture_output=True, text=True, cwd=repo)
    if r.returncode:
        raise SystemExit(f"discovery failed:\n{r.stderr[-4000:]}")
    return json.loads(r.stdout)


def discover(repo):
    """-> (import roots, frozen module files, opened data files). Refuses unless the roots are a fixed point."""
    first = _child(repo, RUNNER_ROOTS)
    roots = RUNNER_ROOTS + [r for r in first["roots"] if r not in RUNNER_ROOTS]
    second = _child(repo, roots)
    if second["modules"] != first["modules"]:
        diff = {k: (first["modules"].get(k), second["modules"].get(k))
                for k in set(first["modules"]) | set(second["modules"]) if first["modules"].get(k) != second["modules"].get(k)}
        raise SystemExit(f"modules resolve differently from the declared roots: {diff}")
    if [r for r in second["roots"] if r not in roots]:
        raise SystemExit(f"roots added after setup: {[r for r in second['roots'] if r not in roots]}")
    return roots, sorted(set(second["modules"].values())), sorted(set(first["opened"]) | set(second["opened"]))


def ident_files(repo):
    """The identification process's inputs (fb2_run.child_files, plus the process's own file)."""
    a3 = "outputs/qshift_adapt3"
    fz = json.loads((repo / a3 / "ADAPT3B_FREEZE.json").read_bytes())
    return set(fz["files"]) | {f"{a3}/ADAPT3B_FREEZE.json", f"{a3}/results/analysisB1/TABLE.json",
                               "outputs/qshift_fb2/ident_child.py"}


def traced_inputs(repo):
    fid = json.loads((repo / FIDELITY).read_bytes())
    if fid.get("all_pass") is not True:
        raise SystemExit("fidelity did not pass")
    return set(fid["traced_inputs"])


def spec(repo):
    roots, modules, opened = discover(repo)
    book = json.loads((repo / f"{REL}/FB3_SEEDS_A2.json").read_bytes())
    reserved = sorted(book["screened"])
    files = sorted(set(modules) | set(opened) | set(DATA) | {TRAINING, FIDELITY} | set(reserved) |
                   ident_files(repo) | traced_inputs(repo))
    bad = [f for f in files if any(m in Path(f).name for m in SEAL_MARKERS) or "/work/" in f or "__pycache__" in f]
    if bad:
        raise SystemExit(f"refused inputs: {bad}")
    sys.path[:0] = [str(repo / r) for r in roots]
    import fb3_config as C
    import fb3_study as S
    return files, dict(training=TRAINING, seeds=f"{REL}/FB3_SEEDS_A2.json", reserved_seeds=reserved,
                       episodes=S.episodes(), workers=WORKERS, entry={k: f"fb3_study:{k}" for k in ROLES},
                       import_roots=roots, fixed_keys=S.fixed_keys(), limits=LIMITS, arms=list(C.FB3_ARMS),
                       replay=S.REPLAY, imports=RUNNER_MODULES + STUDY_MODULES)


def main(argv):
    (head,) = argv
    repo = PKG.parents[1]
    if (repo / FREEZE).exists():
        raise SystemExit("FB3_FREEZE_A2.json exists")
    files, kw = spec(repo)
    import study_p2 as SP
    (repo / FREEZE).write_bytes(SP.make_freeze(repo, head, files, **kw))
    print(FREEZE, len(files), "files,", len(kw["import_roots"]), "roots")


if __name__ == "__main__":
    main(sys.argv[1:])
