# G2: the v11 P1 checklist against the runner CONF1 would use

**Claude's own reading of the code, not an audit.** It compares each item of `../qshift_v11_p0_hotfix/STUDY_INTEGRATION_CHECKLIST.md` with FB2's runner: `../qshift_fb2/fb2_run.py`, using `../qshift_decoder_bank_v8/runkit.py`. CONF1 would be built from FB2's package, so these are the gaps it would inherit. Codex's `REAL_RUNNER_INTEGRATION_CHECKLIST.md` and `MINIMUM_EVIDENCE_SCHEMA.md` (abc1ae474) stay authoritative. Nothing was run for this note.

Legend: **open** = not done; **partial** = some of it is done in FB2's runner; **elsewhere** = built, but on another unmerged, unverified branch.

## Canonical launcher, preflight, imports (NEW-3)
| Item | FB2's runner | State |
|---|---|---|
| One launcher; no caller-supplied callback or pool | `fb2_run.py run` fixes `episode_job` and the job list, and the CLI takes no hook. But `runkit.run_jobs` accepts any `job_fn`, and the analysis is a separate command. | partial |
| Preflight builds every fixed key with the real factory; a rule for learned keys that do not build | No preflight build: decoders are built when first needed, mid-episode. Truth classes that do not build are skipped at selection (`select_fb2`). A class key named at run time that failed to build would stop the run. | open |
| Fresh interpreter, declared import roots, no stale bytecode, module origins checked | Workers are fresh `spawn` interpreters, and `-B` prevents writing bytecode. Existing `__pycache__` files can still be loaded, and package origins outside the repository are not checked (`check_runtime` checks versions only). | partial |
| Imports, inputs and seeds verified before the first draw, on the bytes used | `check_freeze` hashes every frozen file on disk and in git at start. Workers import later, so a file changed between the check and the import is not caught. | partial |

## Replayable controller evidence (NEW-4, NEW-5)
| Item | FB2's runner | State |
|---|---|---|
| Estimator values against the fitter's bounds, fit mask, residuals, finite values | Not checked. Estimates are recorded as returned. | open |
| Final block's lookahead score validated | Not validated. | open |
| Ordered detector marginals, source windows, library state saved where a claim depends on g, fit or AD3 | Records keep g, the fit summaries, the alarm, the tracker and the library keys. The per-block detector counts behind g are not saved. IDK3's keys depend on the AD3 alarm, so a replay of g needs them. | partial |

## Paired scoring and role separation (NEW-5)
| Item | FB2's runner | State |
|---|---|---|
| Detector, labelled-calibration and evaluation rows in separate role-labelled archives; labels unreachable by policy and decoders | No rows are archived; only per-arm error bits are. The roles are kept apart only by variable names in one process. | open |
| Common row identity and order; an independent scorer can rebuild paired errors | All arms decode the same evaluation rows, and error bits are archived per arm. A scorer could rebuild errors only by re-sampling from the recorded seeds. | partial |
| Evidence tier matches the claims | Not stated in FB1/FB2's results. | open |

## Seeds and sampler provenance
| Item | FB2's runner | State |
|---|---|---|
| Screening list complete and frozen | 37 inventories screened, CF1 and CF2 included, and frozen. Completeness is not checked against a repository-wide search. | partial |
| Each sampler call bound to stream, seed and row count; durable intent before; shape and row identity checked | Seeds are written to the record only after the episode. There is no intent journal, and returned shapes are not checked. | open |
| A seed cannot be consumed twice; possible sampling never retried | One directory is one attempt. But `run_jobs` retries a pre-write infrastructure error with the same seeds, and nothing stops a second directory. **FB2 did consume seeds twice:** the owner-stopped attempt (18 episodes) and the attempt of record used the same seeds. That is disclosed in `FB2_RESULTS.md`; the stopped attempt was never analysed. | open |

## Whole-run limits (NEW-6)
| Item | FB2's runner | State |
|---|---|---|
| Wall-clock limit for the whole lifecycle, from outside | Only `run_jobs`' wait of 20,000 s per job. | elsewhere: `guard11p1.py` on `claude/qshift-v11-p1-run-limits` (5f0005e90), local, unverified, not wired in |
| Memory and disk limits measured in advance | Not measured. | elsewhere (guard), per-study values open |
| Process-tree cleanup by the OS | Not used. The identification child is a separate process. | elsewhere (guard) |

## Reading
- **Nothing on the checklist is closed.** The two biggest gaps are role-separated row archives with an independent scorer, and sampler-call provenance with no seed reuse. Both need changes inside the episode loop.
- **Those changes alter the loop that FB1 and FB2 kept byte for byte.** So CONF1's runner can no longer be shown equal to FB2's by "unchanged loop lines". Its fidelity gate must instead show that it reproduces FB2's record of RX_e1 (keys, errors, bits) with the new evidence added.
- **Proposed order:** (1) the launcher and preflight; (2) the sampler-call journal and the seed-reuse block; (3) row archives and an independent scorer; (4) the guard wired in, and memory and disk measured on one episode; (5) the replay evidence (counts, estimator checks). Each part gets its own tests, then Codex verifies the whole before CONF1 is frozen.
