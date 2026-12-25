# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T217: fewer wrong joins after the cuts

**Goal:** linking never puts the two parts of a cut in one player again, and the evidence says why the other wrong joins after the cuts happen. The full plan is in [the handoff](handoffs/T217/3-technical_planner.json).

**Steps**
1. Failing tests: a cut whose two parts have an uncertain team is joined again today.
2. The linking rule gets the cuts. It leaves those pairs out, and breaks a chain that would bring both parts together through a third tracklet.
3. `scout score-players` on temporary copies of tabela and longer_video, before and after.
4. Docs, ADR-022 and `docs/evidence/T217.md`, with the reason for each wrong join that is left.

**Not here:** another rule for the wrong joins that are left. They are between players of one team, and most touch places where the list of who is who contradicts itself, so a rule for them would be fitted to two clips. No setting changes.

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** the RED of C1 is written and fails with `AssertionError: both parts of a cut are one player` (`assert 0 != 0`): both parts of the cut get player 0. Next is the linking rule.

**Blockers:** none.
