# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T212: possession and events by linked player

**Goal:** when linking joined a broken track, possession counts it as one player, and events no longer suggest a pass from that player to themselves. The full plan is in [the handoff](handoffs/T212/1-technical_planner.json).

**Steps**
1. A failing test: one person has the ball, disappears and comes back with it. The run must have no event.
2. `possessions` names the player instead of the tracklet, and takes the team from any of the player's tracklets. `possession_frames` stays as it is.
3. `events` names the two players, and skips two possessions in a row by the same one.
4. The review queue shows an event's players as in the overlay, such as `P3->P7`. The possession score looks players up by their number.
5. A before-and-after count on the saved detections of tabela and longer_video. Then the docs and `docs/evidence/T212.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** built, with tests, docs and [the count](evidence/T212.md). Next is the review.

**Blockers:** none.
