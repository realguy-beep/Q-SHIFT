"""The study launcher's command line. Run from a clean checkout of the approved freeze commit:

  python -B -E -s outputs/qshift_p1_launcher/launch_p1.py run    <freeze> <run folder> <approved head>
  python -B -E -s outputs/qshift_p1_launcher/launch_p1.py admit  <freeze> <run folder> <output json>

`run` is the start: it verifies the freeze and its preflight, then runs `launch` as the child of the whole-run guard
under the freeze's limits (guarded.py). `launch` started any other way refuses before it claims anything:
  python -B -E -s outputs/qshift_p1_launcher/launch_p1.py launch <freeze> <run folder> <approved head>

Before anything from the repository is imported, sys.path is set to the interpreter's own folders plus the freeze's
declared import roots, read from the committed freeze at HEAD. Everything else is checked by study_p1."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _setup(freeze_rel):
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
    cmd, freeze_rel, run, last = argv
    repo = _setup(freeze_rel)
    import study_p1 as S
    if cmd == "run":
        rec = S.run_guarded(repo, freeze_rel, run, last)
        print(json.dumps(rec, sort_keys=True))
        raise SystemExit(0 if rec["state"] == "ok" else 1)
    if cmd == "launch":
        close = S.launch(repo, freeze_rel, run, last)
        print(close["outcome"])
    elif cmd == "admit":
        pairs, prov = S.admit(repo, freeze_rel, run)
        Path(last).write_text(json.dumps({"n": len(pairs), "provenance": prov}, sort_keys=True) + "\n", encoding="utf-8")
    else:
        raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
