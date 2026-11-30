"""Run every Step D job for one mode, at most 8 at once, then stop (aggregation is a separate step).

  run_dev.py rehearse                 rehearsal seeds, 300 shots per (condition, q); not data
  run_dev.py fake [--shots N]         no stim sampler call; pipeline test
  run_dev.py dev                      real Step D; refuses without DEV_AUTHORIZATION.json
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import t80_contract as K  # noqa: E402
import dev_jobs as J  # noqa: E402

WORKERS = 8


def _sample(args):
    mode, c, qi, base, shots = args
    return J.sample(mode, c, qi, base, shots)["errors"]


def _decode(args):
    mode, c, qi, name, pr, base = args
    return J.decode(mode, c, qi, name, pr, base)["errors"]


def run(mode: str, base: Path | None = None, shots: int | None = None, workers: int = WORKERS) -> dict:
    if mode == "dev" and not (ROOT / "DEV_AUTHORIZATION.json").exists():
        raise SystemExit("Step D sampling is not authorized (DEV_AUTHORIZATION.json missing)")
    t0 = time.perf_counter()
    samples = [(mode, c, qi, base, shots) for c in K.CONDITIONS for qi in range(len(K.QS))]
    skip = ()
    if mode == "dev":  # amendment A2: candidates over the cost cap in REHEARSAL_COST.json are not decoded
        skip = K.over_cap(json.loads((ROOT / "REHEARSAL_COST.json").read_text(encoding="utf-8"))["ms_per_shot"])
    jobs = [(mode, c, qi, name, pr, base) for (c, qi, name, pr) in K.decode_jobs(skip)]
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as ex:
        list(ex.map(_sample, samples))
        t1 = time.perf_counter()
        list(ex.map(_decode, jobs))
    status = {"mode": mode, "sample_jobs": len(samples), "decode_jobs": len(jobs),
              "skipped_over_cap": list(skip), "sample_seconds": t1 - t0, "decode_seconds": time.perf_counter() - t1, "workers": workers}
    work, _ = J.dirs(mode, base)
    J.write_once(work / "RUN_STATUS.json", status)
    return status


if __name__ == "__main__":
    mode = sys.argv[1]
    n = int(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else (60 if mode == "fake" else None)
    print(json.dumps(run(mode, shots=n)))
