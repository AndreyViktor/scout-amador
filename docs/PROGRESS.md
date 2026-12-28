# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T127: the missing tests of events, cuts, corrections and the split

**Goal:** the ten open findings T212/5#R1, T404/5#R1, T404/5#R2, T216/4#R1, T216/4#R2, T216/4#R3, T214/4#R1, T214/4#R3, T107/7#R2 and T109/4#R1 have tests, and each test fails with the wrong code its finding describes. The full plan is in [the handoff](handoffs/T127/1-technical_planner.json).

**Steps**
1. Events and corrections: a player whose team only a later tracklet knows, answers about a player that linking joined, every column of a reviewed event, an event moved to other seconds, and a rejection of people who aren't tracked.
2. Cuts: a part cut again, equal splits, seconds that aren't whole in floats, each colour setting, and a clip at 30 fps.
3. The score of players: joins after a change of person, tracklets with only short stretches, `?` in the list, `--config`, boxes that share exactly the limit, and a run with no cut.
4. The split and the moments: a short holdout, a short tune, a renamed file, and what `scout moments` prints.
5. Each wrong version of the findings tried in a scratch copy, with the test that caught it in `docs/evidence/T127.md`.

**Not here:** product code, unless a test shows a defect. The other rows of [FINDINGS.md](FINDINGS.md).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No failing test comes first, because today's code is right. While planning, a draft of these tests passed on it and caught every wrong version. Older tests already caught two of them: a pipeline that gives no teams, and a split that compares files by name only.

**State:** the tests are written and pass, and each of the 28 wrong versions fails at least one: [evidence](evidence/T127.md). No product code changed. Next is the review.

**Blockers:** none. Flexus lets only a person change a row of FINDINGS.md, so the user marks the ten rows as `virou T127` after the run.
