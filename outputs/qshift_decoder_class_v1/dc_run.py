"""Run every Step D' decode job for one mode, at most 8 at once (aggregation is a separate step).

  dc_run.py rehearse       target-80 rehearsal shots; not data
  dc_run.py dev            target-80 Step D shots; refuses without DEV_AUTHORIZATION.json
Fake mode is driven by the tests (it needs a target-80 fake run in a temporary folder).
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
import dc_contract as K  # noqa: E402
import dc_jobs as J  # noqa: E402

WORKERS = 8


def _decode(args):
    return J.decode(*args)["errors"]


def run(mode: str, base: Path | None = None, src: Path | None = None, workers: int = WORKERS) -> dict:
    if mode == "dev" and not (ROOT / "DEV_AUTHORIZATION.json").exists():
        raise SystemExit("Step D' decoding is not authorized (DEV_AUTHORIZATION.json missing)")
    t0 = time.perf_counter()
    jobs = [(mode, c, qi, name, pr, base, src) for (c, qi, name, pr) in K.decode_jobs()]
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as ex:
        list(ex.map(_decode, jobs))
    status = {"mode": mode, "decode_jobs": len(jobs), "decode_seconds": time.perf_counter() - t0, "workers": workers,
              "python": sys.version.split()[0]}
    work, _ = J.dirs(mode, base)
    J.write_once(work / "RUN_STATUS.json", status)
    return status


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1])))
