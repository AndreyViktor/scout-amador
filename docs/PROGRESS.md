# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T126: a second training on Colab, and swapped videos

**Goal:** the open findings T301/6#R2, T124/4#R1 and T124/4#R2 are dealt with. The full plan is in [the handoff](handoffs/T126/1-technical_planner.json).

**Steps**
1. Notebooks: the training cell picks a new output folder each time it runs, and the download cell reads that name. In both, because the one for WASB also gives the first weights again if the second training is refused.
2. `scout games split`: when a video is now in another game's folder, the message says which entry of `registry.json` to remove, for every such video at once. It still stops, so that a holdout video never becomes a train one without the user knowing.
3. The evidence of T124: with a process that writes for 6 s, none, one or both folders stay, and each one that stays is named.

**Files:** `notebooks/`, `src/scout_amador/pipeline/split.py`, `tests/test_notebooks.py` (new), `tests/test_split.py`, `tests/test_training.py`, and the docs.

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** built, with [its evidence](evidence/T126.md). Next is the review.

**Blockers:** none. Flexus lets only a person change a row of FINDINGS.md, so the user marks the three rows as `virou T126` after the run.
