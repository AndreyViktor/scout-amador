# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T109: the moments to label in a game

**Goal:** `scout moments <game>` chooses the moments to label in a game by its length only, and cuts them: four one-second bursts in a train game, two 15 s clips in a tune or holdout game. The full plan is in [the handoff](handoffs/T109/1-technical_planner.json).

**Steps**
1. A failing test: the command on a made-up train game, with the exact first frames worked out by hand.
2. `pipeline/moments.py`: the game is divided into equal parts, and the moment is in the middle of each. The place comes from `data/registry.json`.
3. The command cuts them with `cut_clip`, and skips those already cut, so an interrupted run can go on.
4. The amounts and lengths go in a new `moments` section of `configs/default.yaml`.
5. Docs, an ADR and `docs/evidence/T109.md`, with a trial on the recording of 2026-11-11 that writes only in a temporary folder.

**Not here:** adding the games to `data/games/` and running this over all of them (T110).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`, and the repo never says which games are holdout or tune.

**State:** built, with tests for the criteria and a trial on the real recording: [evidence](evidence/T109.md). Next is the review.

**Blockers:** none for this task. For T110, two recordings can't be added whole as they are: `GO010915.MP4` of 2026-09-02 can't be read, and the two files of 2026-09-23 have different frame rates. The user should copy them again from OneDrive.
