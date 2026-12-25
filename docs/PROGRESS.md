# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T120: start a clip on its frame when the video starts late

**Goal:** in a file whose video starts later than its sound, a clip starts on the frame its id says. The full plan is in [the handoff](handoffs/T120/1-technical_planner.json).

**Steps**
1. Failing tests, with a video track that starts late: `scout clip` from one file and across a join, and an attack clip with its sound.
2. `_read` adds the video's delay, read by a new `video_delay` in `probe.py`. Both kinds of clip use `_read`.
3. Docs and `docs/evidence/T120.md`.

**Not here:** cutting again any clip that exists. No recording in `data/` that can be read starts late.

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** the fix is in, and the tests that failed pass. Files that start on time are cut as before: [evidence](evidence/T120.md). Next is the review.

**Blockers:** none.
