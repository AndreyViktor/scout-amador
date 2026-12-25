# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T403: the review queue, most important first

**Goal:** the review queue starts with the doubts whose answer could change the most events, and each row says why it is where it is. The full plan is in [the handoff](handoffs/T403/1-technical_planner.json).

**Steps**
1. A failing test: a small scene through the pipeline, where today a short track comes first only because it is earliest.
2. Count, for each doubt, the known events its answer could change. For an unknown team, that is every event waiting for that player's team. For two tracks that may be one player, the events of the one with fewer.
3. Sort by that count. Ties go by kind (events, ball gaps, link doubts, short tracks), then the longer one, then the earlier one.
4. A new column, `why`, says the count, where it comes from, and how long the doubt lasts.
5. Docs, an ADR and `docs/evidence/T403.md`, with the order on tabela and longer_video.

**Not here:** the page that plays each doubt and saves the answer (T405), and answers to link doubts, which no correction can hold yet.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** RED confirmed in `tests/test_review_order.py`: the first row is the short track 0, not the event P0->P1. Next is the developer.

**Blockers:** none.
