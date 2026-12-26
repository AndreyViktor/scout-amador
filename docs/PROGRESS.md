# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T305: train WASB on Colab

**Goal:** a notebook that trains WASB on the same clips as RF-DETR, with the same games on each side, and weights that `scout bench` loads. The full plan is in [the handoff](handoffs/T305/1-technical_planner.json).

**Steps**
1. A failing test: `scout training-set --format wasb`, `scout train` and `scout bench`, one after the other, on made-up clips.
2. The set: windows of 3 frames in a row, in the layout that WASB's own reader opens, in `data/training/ball-wasb/`.
3. The training: our own loop over WASB's network, with the authors' published loss. `scout train` sees from the set which model to train.
4. `notebooks/train_wasb.ipynb`, which only installs, calls `scout train` and gives the files back.
5. A run of a few steps with real bursts in a temporary folder, the docs, ADR-029 and `docs/evidence/T305.md`.

**Starts from nothing.** The user hasn't said yet whether the training may start from the published weights, so this task doesn't use them and has no option for it. They have to answer before the real training, T306.

**Not here:** the real training (T306), and any figure of quality (T307).

**Checks:** diff-check, task-evidence, progress, lint, format, test. No session writes in `data/`.

**State:** built, with [the evidence](evidence/T305.md). Next is the review.

**Blockers:** none for this task.
