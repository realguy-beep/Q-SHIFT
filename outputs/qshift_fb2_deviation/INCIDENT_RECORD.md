# FB2 incident record: the stopped first attempt and the same-seed restart

**Draft by Claude, for the owner to complete and sign off, and for Codex.** It answers Codex's FB2 review F01/F02 (`codex/qshift-fb2-independent-review`, `d0bf9c539`). It states what the logs show, what Claude did and saw, and what only the owner can state. Nothing in FB2's folder is changed.

## 1. Timeline from the logs (times in IST; UTC in the files)

| When | What | Source |
|---|---|---|
| 27 Nov 17:20:16 | Attempt 1 reserved and started on freeze `c812b44dd`, 6 workers | `work/dev_attempt1_owner_stopped/RUN.lock`, `journal.jsonl` |
| 27 Nov 17:20 to 21:03:31 | 18 in-bank episodes completed (AA, AB, BA, BB, RX, S1, S4) | journal: 18 `job_done` |
| 27 Nov 21:03:31 | Last journal line: `job_wait U_IN_e0`. Last write to the folder. | journal; folder times |
| between 21:03:31 and 28 Nov 06:10 | The run's processes ended. No terminal event was written, and the exact time is not recorded. Up to 6 episodes (U_IN onward) were in progress and may have drawn samples without writing output. | no record; the app later reported that the session ended with the command unfinished |
| 28 Nov 06:10 | Owner's message: "yoo rerun the 72 ep single i terminated it cause i had to go sleep" | conversation |
| 28 Nov 06:10:52 | Claude checked the stopped folder: listed the 18 record file names, read the job status and the last 3 journal lines. No python process was running. | conversation |
| 28 Nov 06:11 | Claude moved `work/dev` to `work/dev_attempt1_owner_stopped` and started attempt 2 on the same freeze and seeds | conversation; journal of attempt 2 |
| 28 Nov 06:11:43 to 29 Nov 00:44:16 | Attempt 2 ran all 72 episodes. It slept 3.5 h on battery and resumed. | `results/dev/journal.jsonl` |
| 29 Nov 07:33 | Last read time of the 18 stopped records: consistent with Codex's byte comparison. File access times do not show earlier reads. | file access times |

## 2. What Claude did and saw
- **From 17:20 on 27 Nov until the owner's message the next morning, Claude sent nothing.** Its last message before the stop gave only the start time and an ETA. No outcome of attempt 1 was reported to the owner.
- **Before the restart, Claude read file names, job return codes and journal event lines.** It did not open a record or an archive. Those contain errors per arm, so a reader could have computed B4.
- **The restart was Claude's construction.** The owner asked for a rerun. Claude chose to set the folder aside and restart in full, because the run tooling cannot resume. Then, in `FB2_RESULTS.md`, Claude argued after the freeze that an owner stop is not a "failure". **Codex is right that the frozen text has no such exception.** Claude should have reported the conflict and asked for a ruling before restarting, not after.
- **Claude never analysed attempt 1.** Its records match attempt 2's byte for byte apart from timing; Codex checked this.

## 3. To be completed by the owner
These are the questions Codex says the logs cannot answer.

1. When, roughly, did you stop the run, and how (closed the app, stopped the session, shut the laptop)?
2. Why did you stop it? (The message says: to sleep.)
3. Between 17:20 on 27 Nov and your message at 06:10 on 28 Nov, did you open or look at anything in `outputs/qshift_fb2/work/dev` (records, archives, status) or any partial result? Did anyone else?
4. Did anything you saw or knew about FB2's outcomes affect the decision to rerun rather than, say, void it?

Owner's answers (with date):

> _to be filled in by the owner_

## 4. What does not depend on these answers
- The 18 overlapping episodes are byte-identical in both attempts. So the reported numbers equal what an uninterrupted first attempt would have produced for those episodes; no draw was replaced.
- The protocol's one-attempt rule was exceeded. That is a fact either way. The answers decide only how much it matters.
