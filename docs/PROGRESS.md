# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T408: say when events may depend on a joined short track

**Goal:** the review queue no longer says that no event depends on a short track that linking joined, when its player has events. The full plan is in [the handoff](handoffs/T408/1-technical_planner.json).

**Steps**
1. Failing tests: a joined short track that made the only event of a scene, and the exact text in the existing test of short tracks.
2. `why` in `short_tracks` says how many events its player has, and that they may depend on it. `review` gets a new version.
3. Docs, ADR-021 and `docs/evidence/T408.md`.

**Not here:** finding out which tracklet each event came from, or changing the order. A joined short track still counts 0, as ADR-021 decided.

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** RED written in `tests/test_review_order.py`: the pipeline test of C1, the text of tracklet 5 with 3 events, and a joined track whose player has none. All three fail for the cause the plan gives. Next is the developer's change in `review/flags.py`.

**Blockers:** none.
