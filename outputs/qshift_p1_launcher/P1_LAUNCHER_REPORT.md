# P1, part 1: fixed launcher, preflight, fresh interpreter, module origins (Codex v11 NEW-3)

Base: run-limits branch `5f0005e90`, which sits on the P0 hotfix `066c15289`. New folder only; no earlier file changed. **Claude's own work, not an audit.** No Stim sampling, no study data, no experiment. DB8 remains VOID under its original Section 8. CF2 remains NOT CONFIRMED. This is not a GO.

## What it does
| Checklist item (STUDY_INTEGRATION_CHECKLIST, NEW-3) | Implementation |
|---|---|
| One launcher; no caller-supplied callback or pool | `study_p1.launch(repo, freeze, run_dir, approved_head)` takes no callable. The freeze names job, preflight, seed keys, episodes and admission as `module:function`; each is resolved only from a frozen module with the frozen bytes. The lifecycle's own pool is used. |
| Preflight builds every fixed key; a declared rule for learned keys | The study's frozen preflight must report exactly the freeze's `fixed_keys`, all `ok`, before anything is reserved. `learned_key_rule` must be `stop_run`, which is what the lifecycle does. |
| Fresh interpreter, declared import roots, no stale bytecode, module origins | `envcheck.py`: `-B -E -s` and no pycache prefix; `sys.path` is the declared roots plus the install's folders only; no cached bytecode beside a frozen source; every loaded file is frozen repository code, standard library, or a file of a frozen distribution at its frozen version matching its RECORD hash. |
| Checked before the first draw and on the bytes used | The checks run in the launcher (twice during verify), in each worker when its job starts, again immediately before `sampling_intent`, and before every commit. |

`launch_p1.py` is the command line. It sets `sys.path` from the committed freeze before importing anything from the repository.

## Tests (`tests/test_launcher.py`, 15, all pass: 8 integration in 346 s, 7 unit in 12 s)
Integration tests use real processes on a temporary git repository with a fake study (numpy draws; Stim samplers blocked):
- **Success:** launch, then admit 3 episodes.
- **Refused before any reservation:** each of the three flags missing; stale bytecode; a fixed key that does not build; an undeclared learned-key rule; a loaded distribution missing from the freeze.
- **Not admitted:** an entry point in an unfrozen module.
- **Stopped in the worker, before its first draw:** a job that imports a module from outside the repository. There is no `sampling_intent` and nothing is committed.

Unit tests cover the flags, the path rule, RECORD hashes (a changed byte and a missing hash both fail), loose modules, repository bytes and stale bytecode.

**Not done:** deliberate faults injected into the checks themselves, to show that each test catches its own fault. That is planned before Codex verifies.

## Found
- **This machine's `PYTHONPATH` adds an unrelated folder to every interpreter.** FB1 and FB2 ran without `-E`, so that folder was on their import path. Whether anything was imported from it was not recorded, because FB2's input trace keeps repository files only, and nothing would have stopped it.
- **The origin checks cost about 15–20 s per process,** mostly to read installed package metadata. Verified files are cached per process.

## Still open
- **Seed and attempt ledger outside the run folder.** Codex's FB2 review (F01) asks for one, and moving a folder must not reset it.
- Sampler-call binding, row archives with an independent scorer, wiring in the guard, and replay evidence (P1 parts 2–5).
- **Trust limits:** the standard library is trusted by location and Python version, not hashed, and compiled caches of site-packages are not checked.
