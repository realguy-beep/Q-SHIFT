# ADAPT2 results

Freeze 9144fe7cb. One sampled run, approved by the owner ("Run ADAPT2"): 1,797 samples, 28.8 million detector rows, 79 s, peak 1.06 GB under a Windows cap of 8 GB. Every check in section 5 passed; two analyses are byte-identical (`REPEAT_HASHES.json`). Development evidence, identification only. One author (Claude), **no independent review**. DB8 stays VOID with numerical NO ADVANCE; CF2 stays NOT CONFIRMED.

## Predeclared reading (F1, one block): **not supported overall**

| # | Criterion | Counts | 95% bound | Rule | Pass |
|---|---|---|---|---|---|
| C1 | IN: right class, accepted | 414 of 418 | lower 97.8% | ≥ 90% | yes |
| C2 | IN: wrong class accepted | 0 of 418 | upper 0.7% | ≤ 3% | yes |
| C3 | **OUT: accepted as some class** | **126 of 764** | **upper 18.9%** | ≤ 10% | **no** |
| C4 | NULL: wrong class accepted | 3 of 200 | upper 3.8% | ≤ 5% | yes |

**IN_SUPPORTED: yes. OPEN_SET_SUPPORTED: no. ADAPT2 does not support fast identification, and the rule must not be used in a controller** (protocol section 4). The next work is the reject rule or a safe fallback.

## Other numbers (change nothing)

| | F0, 1 block | F0, 2 blocks | F1, 1 block | F1, 2 blocks |
|---|---|---|---|---|
| IN right and accepted, of 418 | 393 | 408 | 414 | 414 |
| IN right, ignoring the reject rule | 398 | 413 | **418** | **418** |
| IN wrong and accepted | 20 | 5 | 0 | 0 |
| OUT accepted, of 764 | 601 | 293 | 126 | 65 |
| OUT accepted, upper bound | 81% | 41% | 18.9% | 10.4% |
| NULL wrong and accepted, of 200 | 74 | 28 | 3 | 1 |

- F1 fails C3 at two blocks as well (10.4% against 10%).
- **OUT by burst strength, F1 one block:** accepted 75 of 255 at q = 0.008, 34 of 277 at 0.010, 17 of 232 at 0.013. Weak bursts outside the catalogue are the hard ones.
- The three NULL errors at one block were OFF named as a class; A was named correctly 100 of 100 times.
- IN rejections (4): 2 at q = 0.010 and 2 at 0.013.
- Background carry: the pick was the nearest or next grid value in every case.

## Limits

1. The catalogue is DESIGN and SEEN only. **With HELD's classes, more wrong names are possible.** 418 of 418 holds without those rivals.
2. The state before the change is taken as known (A), the alarm as given, the noise as piecewise constant.
3. The reject threshold is calibrated on SEEN classes and applied to others.
4. OUT is weight-4 DESIGN only. X09-like near neighbours were not tested as truths: X09 is excluded by design.
5. No flip, decoding, error or harm is measured. DESIGN classes were used in earlier analytic studies, and the study is not blind.
6. C3 was the predeclared weak point; the threshold and features must not now be tuned on these 764 samples.

## Files

`results/analysis1` and the run's `journal.jsonl`, `START.json`, `DONE.json` are committed. `stats.jsonl` (58 MB) and `results/analysis2` stay local; their SHA-256 values are in `REPEAT_HASHES.json`. The raw rows were not stored; each is reproducible from its seed and its hash is in the journal.
