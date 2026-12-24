# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T211: the linking stage

**Goal:** `scout run` joins broken tracklets into players and saves who is who. Joins it isn't sure about go to the review queue, and the overlay shows the player's number beside the tracklet's. The full plan is in [the handoff](handoffs/T211/1-technical_planner.json).

**Steps**
1. A failing test: in a run where one person disappears and comes back, both tracklets get the same player.
2. The `linking` stage, after `teams`. It calls `link_tracklets` as it is, and saves `tracklet_players` and `link_doubts`.
3. The review queue takes its `id_switch` items from those doubts, in place of its own guess, which would repeat or contradict them.
4. The overlay writes both numbers, such as `#29 P10`.
5. A full run on tabela and longer_video in a temporary copy, with the overlay. Then the docs and `docs/evidence/T211.md`.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** RED written. Two tests in `tests/test_linking_stage.py` cover C1 (the join, and the tie that stays `unavailable`). Both fail because the run has no `linking` stage. Next is the developer's `linking` stage; C2 to C4 still need their tests.

**Blockers:** none.
