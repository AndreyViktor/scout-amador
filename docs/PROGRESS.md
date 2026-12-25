# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T216: cut a tracklet where the shirt changes colour

**Goal:** when the shirt of a tracklet changes colour for good, it is probably another person from there on, so the tracklet becomes two. `scout score-players` then says how many changes of person are left, and how many cuts were wrong. The full plan is in [the handoff](handoffs/T216/1-technical_planner.json).

**Steps**
1. A failing test: tracklets with hand-made colour votes, of which only the ones that change for good are cut.
2. The rule, in `tracking/cuts.py`, with T213's two limits as settings: the difference in the share of votes, and the seconds of votes needed on each side.
3. A new stage, `cuts`, between `players` and `teams`. It saves the cut `tracklets` and a table of the cuts. Every later stage reads those tracklets.
4. `scout score-players` scores the cut tracklets, and says which cuts were right, wrong or not judged.
5. Docs, an ADR and `docs/evidence/T216.md`, with both clips before and after, scored in a temporary copy.

**Not here:** changing the linking rule, also where it joins the two parts of a cut again. The evidence counts those.

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** implemented, with tests for every criterion, and both clips scored before and after: [evidence](evidence/T216.md). Most changes of person are gone, but there are more wrong joins. Next is the review.

**Blockers:** none.
