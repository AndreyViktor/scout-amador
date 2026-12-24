# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T202: `scout bench` scores a tracker

**Goal:** `scout bench` also scores the ball table that the `ball` stage would give: recall, precision and the share of frames where it says "unavailable", overall and by zone. The full plan is in [the handoff](handoffs/T202/1-technical_planner.json).

**Steps**
1. A failing test that runs `scout bench` on a small clip with a fake detector.
2. `score_tracker` in `evaluation/ball.py`. It takes any `ball` table, so T203 can use it.
3. `track_ball` in `tracking/ball.py`, the filters and the baseline in one call, used by the `ball` stage and the benchmark. The stage's output doesn't change.
4. The tracker's lines in `scout bench`, and its result in `results.json`.
5. Run it on a temporary copy of clip01, then the docs and `docs/evidence/T202.md`.

**Checks:** diff-check, lint, format, test. No session writes in `data/`.

**State:** steps 1 to 5 are done, and [the evidence](evidence/T202.md) is written. Next is the review.

**For the review:** the run on the sandbox's CPU fails the parity check, so it doesn't count. As the plan foresaw, the baseline's score comes from the candidates saved on the Mac's GPU.

**Blockers:** none.
