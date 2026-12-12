"""Stage 2's step process: the run's protocol loop (step_child.serve) with fb3_study.step, for fidelity_fb3.py.

There is no freeze yet, so the environment and origin checks of the run's step process are replaced by tracing: every
repository file this process opens or imports is written to <trace json> when the runner closes it. The freeze
(freeze_fb3.py) takes those files. Started by fidelity_fb3.FidelityStep only.

  python -B fidelity_step.py <trace json>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
REPO = OUT.parent
RUNNER_ROOTS = ("qshift_p1_launcher", "qshift_v11_p0_hotfix", "qshift_decoder_bank_v11", "qshift_decoder_bank_v8")


def main(trace_path):
    seen = set()

    def hook(ev, a):
        if ev == "open" and a and isinstance(a[0], (str, Path)):
            try:
                p = Path(a[0]).resolve()
            except (OSError, ValueError):
                return
            if p.is_relative_to(REPO) and not p.is_relative_to(HERE / "work"):
                seen.add(p)

    sys.addaudithook(hook)
    sys.path[:0] = [str(HERE)]
    sys.path += [str(OUT / r) for r in RUNNER_ROOTS]
    import fb3_config as C
    import fb3_study as S
    import step_child

    def record():
        mods = {Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
        files = {p for p in seen | mods if p.is_relative_to(REPO) and p.is_file() and p.suffix != ".pyc"}
        Path(trace_path).write_text(json.dumps(sorted(p.relative_to(REPO).as_posix() for p in files)), encoding="utf-8")

    step_child.serve({"replay": S.REPLAY, "arms": list(C.FB3_ARMS)}, lambda: S.step, record)


if __name__ == "__main__":
    main(sys.argv[1])
