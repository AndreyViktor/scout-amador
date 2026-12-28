# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T125: the missing tests of the benchmark and of the training

**Goal:** the six open findings T305/4#R1, T305/4#R2, T207/5#R1, T207/5#R2, T302/4#R1 and T302/4#R2 have tests, and each test fails with the wrong code its finding describes. The full plan is in [the handoff](handoffs/T125/1-technical_planner.json).

**Steps**
1. Tiles: people who overlap a little, a small box in front of a big one, cut boxes, the image's right edge, and a removed box that removes nothing. Also a tiled model with `crop_top`, built by `make_detector`.
2. WASB: the heat of the published weights on a made-up image, a weights file that would run code, the least heat, the crop in `scout bench`, and the time per frame.
3. WASB's training: which side it learns from, the colours, a check that changes nothing in the network, and shuffled and mirrored samples.
4. Each wrong version of the findings tried in a scratch copy, with the test that caught it in `docs/evidence/T125.md`.

**Not here:** product code, unless a test shows a defect. The other rows of [FINDINGS.md](FINDINGS.md).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No failing test comes first, because today's code is right. While planning, a draft of these tests passed on it and caught every wrong version.

**State:** the tests are written and pass, and every wrong version was caught: [evidence](evidence/T125.md). No product code changed. Next is the review.

**Blockers:** none. Flexus lets only a person change a row of FINDINGS.md, so the user marks the six rows as `virou T125` after the run.
