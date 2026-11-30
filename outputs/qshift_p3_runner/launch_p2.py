"""The P3 study command line. Run from a clean checkout of the approved freeze commit:

  python -B -E -s outputs/qshift_p3_runner/launch_p2.py run   <freeze> <run folder> <approved head>
  python -B -E -s outputs/qshift_p3_runner/launch_p2.py admit <freeze> <run folder> <output json>

`run` and `admit` read only the committed freeze and start the inner command as the guard's child; every piece of
study code runs inside the guard. The inner commands (`launch`, `admit-inner`) refuse when started any other way.
Before anything from the repository is imported, sys.path is set to the interpreter's own folders plus the freeze's
declared import roots, read from the committed freeze at HEAD."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def setup(freeze_rel):
    here = Path(__file__).resolve().parent
    git = ["git", "--no-replace-objects", "-C", str(here)]
    repo = Path(subprocess.run(git + ["rev-parse", "--show-toplevel"], capture_output=True, check=True, text=True).stdout.strip())
    raw = subprocess.run(git + ["cat-file", "blob", f"HEAD:{freeze_rel}"], capture_output=True, check=True).stdout
    roots = json.loads(raw)["import_roots"]
    inst = {Path(sys.base_prefix).resolve(), Path(sys.prefix).resolve()}
    keep = [e for e in sys.path if e and any(Path(e).resolve() == r or Path(e).resolve().is_relative_to(r) for r in inst)
            and not Path(e).resolve().is_relative_to(repo)]
    sys.path[:] = [str((repo / r).resolve()) for r in roots] + keep
    return repo


def main(argv):
    cmd, freeze_rel, *rest = argv
    if cmd in ("launch", "admit-inner") and os.environ.get("TEMP"):
        os.makedirs(os.environ["TEMP"], exist_ok=True)          # inside the guard record (guarded2.run)
    repo = setup(freeze_rel)
    import study_p2 as S
    if cmd == "run":
        rec = S.run_guarded(repo, freeze_rel, *rest)
        print(json.dumps(rec, sort_keys=True))
        raise SystemExit(0 if rec["state"] == "ok" else 1)
    if cmd == "launch":
        close = S.launch(repo, freeze_rel, *rest)
        print(close["outcome"])
        raise SystemExit(0 if close["outcome"] == "succeeded" else 1)
    if cmd == "admit":
        res = S.admit_guarded(repo, freeze_rel, *rest)
        print(json.dumps({"run_id": res["run_id"], "scores": res["scores"]}, sort_keys=True))
        return
    if cmd == "admit-inner":
        S.admit_inner(repo, freeze_rel, *rest)
        return
    raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
