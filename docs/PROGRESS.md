# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T311: the possession score

**Goal:** score the engine's possessions against labels written by a person, by team and by player, and set the format of those labels. The full plan is in [the handoff](handoffs/T311/1-technical_planner.json).

**Steps**
1. A failing test with a small example whose score is worked out by hand.
2. `score_possession` in a new `evaluation/possession.py`: labelled, reported and right seconds, recall and precision, for each team and each player.
3. Readers for the two files a person writes: the labels (`start_s`, `end_s`, `team`, `player`), and the list that says who each tracklet of a run is. They share the CSV reader of `score-attacks`.
4. `scout score-possession`, which scores the last run and writes nothing.
5. Tests for time that can't be judged, empty scores and bad files.
6. A check of the plumbing on clip01, then the docs and `docs/evidence/T311.md`.

**Checks:** diff-check, lint, format, test. No session writes in `data/`.

**State:** built, with tests and [evidence](evidence/T311.md). Next is the review.

**Blockers:** none. For T313, the score by player will also need the user to say who is who in that run.
