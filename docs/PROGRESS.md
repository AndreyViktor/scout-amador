# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T122: export labels for training only from train games

**Goal:** `scout export` refuses a clip of a tune game too, not only of a holdout game. The full plan is in [the handoff](handoffs/T122/1-technical_planner.json).

**Steps**
1. Failing tests, on a clip that could be exported: from a tune game it is refused in both formats, with nothing written. Tests that already pass guard the rest: holdout, train, and a clip whose game isn't in the split.
2. `refuse_unless_train` in `pipeline/split.py`, which recognises a clip's game as `refuse_holdout` does. `pipeline/export.py` calls it.
3. Docs and `docs/evidence/T122.md`.

**Not here:** the benchmark and the score commands. They still accept tune games, which are there for that.

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** tests written. The RED fails as planned: the two tune cases of export. Next is the developer's rule.

**Blockers:** none.
