"""Sampler process. Refuses unless ADAPT2_APPROVED equals the freeze hash passed by the parent; used only by `run`.

stdin: one JSON line {"pairs", "freeze", "fake"} then one line per job {"id", "part", "circuit", "seed", "shots", "cuts"}.
stdout: one JSON line per job. `fake` replaces Stim by random bits (tests; nothing is sampled from a circuit)."""
import hashlib
import json
import os
import sys

import numpy as np

from features import sums


def main():
    head = json.loads(sys.stdin.readline())
    fake = head["fake"]
    if not fake:
        if not head["freeze"] or os.environ.get("ADAPT2_APPROVED") != head["freeze"]:
            raise SystemExit("sampling is not approved")
        import stim
    for line in sys.stdin:
        j = json.loads(line)
        if j["seed"] < 2 ** 32 or j["seed"] >= 2 ** 62:
            raise SystemExit("seed out of range")
        if fake:
            x = np.random.default_rng(j["seed"]).random((j["shots"], 120)) < 0.03
        else:
            x = stim.Circuit(j["circuit"]).compile_detector_sampler(seed=j["seed"]).sample(shots=j["shots"])
        if x.shape != (j["shots"], 120):
            raise SystemExit("unexpected shape")
        print(json.dumps({"id": j["id"], "part": j["part"], "rows": int(x.shape[0]),
                          "rows_sha256": hashlib.sha256(np.packbits(np.asarray(x, bool), axis=1).tobytes()).hexdigest(),
                          "sums": [sums(x[:c], head["pairs"]).tolist() for c in j["cuts"]]}), flush=True)


if __name__ == "__main__":
    main()
