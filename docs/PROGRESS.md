# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T205: motion as a second source of ball candidates

**Goal:** the tracker can use motion blobs beside the detector's candidates without comparing their scores, and `scout bench` shows by zone what that adds and what the caps cost. The defaults still use the detector only: T206 decides that. The full plan is in [the handoff](handoffs/T205/2-technical_planner.json).

**Steps**
1. Failing tests: strong blobs don't push out the detector's candidates, a blob is worth a fixed amount on the path, and the benchmark has both results.
2. The ball filters work on each source apart: the minimum score is the detector's, and the cap counts per source.
3. In the path search a blob earns `ball_path.motion_worth`, whatever its brightness. A position that comes from one is `inferred`, with `motion` as its source.
4. `scout bench` finds the blobs in the extracted frames, and scores the detector alone and with motion: reachable at each step, and the tracker, by zone.
5. Measure clip01, then the docs and `docs/evidence/T205.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** all five steps are done, and the RED test passes. The numbers are in [the evidence](evidence/T205.md). Next: the review.

**Blockers:** none. Motion puts the ball among the candidates far more often, but the tracker finds only a little more and is wrong much more often.
