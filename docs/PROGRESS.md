# Progress

Flexus keeps the plan and result of the task it is on here. Where the project stands is in [status.md](status.md).

## T301: train RF-DETR Small on Colab

**Goal:** a notebook that installs this package on Colab and trains RF-DETR Small on crops of the first 50 bursts, and weights that `scout bench` can use. The full plan is in [the handoff](handoffs/T301/1-technical_planner.json).

**Steps**
1. Failing tests: the training set's two sides come from different train games, and the detector knows the ball in weights with one class. Today such weights load without an error and never find a ball.
2. `scout training-set`, run on the Mac because the split is there: crops in the layout RF-DETR reads, in `data/training/ball/`.
3. `scout train`, which writes the weights with the settings and clips behind them, and the detector's change to read them.
4. `notebooks/train_rfdetr.ipynb`, which only installs, calls `scout train` and gives the files back.
5. A run of a few steps with real bursts in a temporary folder, the docs, an ADR and `docs/evidence/T301.md`.

**Not here:** the real training (T303), and any figure of quality (T304).

**Checks:** diff-check, task-evidence, progress, lint, format, test.

**State:** the two commands, the notebook, their tests and the docs are done: [evidence](evidence/T301.md). [The review](handoffs/T301/4-reviewer.json) asked for one correction, now made: the notebook's training cell would crash on Colab, because of the plotting backend its kernel sets. Next is the review.

**Blockers:** none. The notebook can't be tried on Colab in this task.
