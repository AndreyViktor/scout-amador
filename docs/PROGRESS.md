# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T210: the linking rule

**Goal:** a function that says which tracklets belong to the same player, from position, time gap, team and torso colour. When it isn't sure, it doesn't join, and says why. No stage uses it yet: that is T211. The full plan is in [the handoff](handoffs/T210/1-technical_planner.json).

**Steps**
1. A failing test where two pieces of one player should be joined.
2. `link_tracklets` in a new `tracking/linking.py`, starting from the last part of the lab's two scripts. A tracklet is joined only to a partner that is clearly better than any other.
3. `mean_colour` in `teams/color.py`: one colour per tracklet, from the saved torso histograms.
4. The settings in a new section, `linking`. No stage reads it, so no saved run is redone.
5. Tests for each reason to join, each reason not to, and ties.
6. A try on tabela and longer_video, then the docs and `docs/evidence/T210.md`.

**Checks:** diff-check, lint, format, test. No session writes in `data/`.

**State:** the rule, its settings, tests and docs are written, and it was tried on both clips: [evidence](evidence/T210.md). The [review](handoffs/T210/4-reviewer.json) found the code right, but asked for tests of how the distance is measured. Those are written, and the code didn't change. Next is a new review.

**Blockers:** none.
