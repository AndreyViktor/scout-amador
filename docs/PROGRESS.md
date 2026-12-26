# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T124: fix the open findings that can lose or show something

**Goal:** the five defects T107/7#R1, T119/4#R1, T119/4#R3, T214/4#R2 and T405/6#R3 are gone, and the three tests that T119/4#R2, T120/4#R1 and T217/7#R1 ask for exist. The full plan is in [the handoff](handoffs/T124/1-technical_planner.json).

**Steps**
1. Failing tests: a replaced holdout video, a signal while a draft's folder is removed, a folder that can't be removed, and a name as a key of a wrong list.
2. `scout games split` keeps the fingerprint of a replaced file and says so.
3. `scout draft` holds signals back while it removes its folder, tries again for a few seconds, and if that fails imports the draft and names the folder.
4. A refused list of who is who never shows a key that isn't a number.
5. The page of `scout review` takes the new teams also when another doubt is already open. It is checked by hand with Node, on the real page: the repo has no tests for pages.
6. The three missing tests, each tried against the wrong code it should catch.
7. The docs and `docs/evidence/T124.md`.

**Not here:** the other rows of [FINDINGS.md](FINDINGS.md).

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** implemented, with [the evidence](evidence/T124.md). Next is the review.

**Blockers:** none for the code. Flexus lets only a person change a row of FINDINGS.md, so the user marks the eight rows as `virou T124` after the run.
