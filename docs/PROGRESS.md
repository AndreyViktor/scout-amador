# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T404: corrections to events and teams

**Goal:** what a person says about an event or a player's team goes into `corrections.jsonl`, and every `scout run` applies it. A corrected event is `reviewed`, and stays so even when the stages run again with other settings and the player numbers change. The full plan is in [the handoff](handoffs/T404/1-technical_planner.json).

**Steps**
1. A failing test: correct an event, run again, and run again with a setting that no longer finds it. It must be there as `reviewed`.
2. The format: two new kinds of line, `event` and `team`. They point at people by time and place in the picture, never by tracklet or player number. A bad line is refused, with a clear error.
3. The runner gives a stage the corrections of its kind, and they count in its key. A game without any keeps its saved runs.
4. `teams` applies team corrections, so linking, possession and events follow them. `events` puts the corrected events in place of the candidates they answer.
5. Docs, an ADR and `docs/evidence/T404.md`.

**Not here:** the page that saves the answers (T405), and the order of the queue (T403).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** built, with tests, docs and [the evidence](evidence/T404.md). Next is the review.

**Blockers:** none.
