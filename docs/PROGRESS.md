# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T204: the path search in the `ball` stage

**Goal:** the `ball` stage, `scout bench` and `scout attacks` all choose the ball with `best_path`. Short gaps are filled and marked `inferred`, and nothing takes a filled position for a ball that was seen. On go010934 every goal keeps its clip. The full plan is in [the handoff](handoffs/T204/1-technical_planner.json).

**Steps**
1. Failing tests: the stage fills a short gap, and a short visit to a goal still counts at a few looks per second.
2. `track_ball` ends in `best_path`. The stage declares the `ball_path` settings, and its version goes up.
3. `scout attacks` divides the price of starting a path by the number of frames it steps over. At the full price, short visits to a goal are dropped.
4. Possession and the label tool use only positions that were detected. The overlay can draw a filled one.
5. Compare before and after on the saved detections of go010934 and 2026-11-11, in a temporary copy. Time a full game. Then the docs and `docs/evidence/T204.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** RED written for C1 (a short gap is `inferred`), in `tests/test_ball_tracking.py`. It fails with `unavailable` where `inferred` is expected. The other criteria have no test yet. Next is the developer's implementation.

**Blockers:** none. A trial for the plan suggests that the attack clips stay about as good as they were, and don't get better.
