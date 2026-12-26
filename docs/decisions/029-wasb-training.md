# ADR-029: WASB trains from nothing, in our own loop, on the clips that RF-DETR trains on

## Status
Accepted

## Date
2026-12-26

## Context
E4 trains WASB on the same clips as E3 ([ADR-027](027-first-ball-training.md)), to see if a model that looks at 3 frames finds more balls in the air or far away. WASB's repository has code to run the model and its loss, but no training loop.

Its published weights have no licence of their own, and are [for measuring only](028-wasb-weights.md). Whether a training may start from them is the user's decision, still open.

## Decision
- **The training starts from random weights.** Nothing in it reads the published ones, and there is no option for it.
- **`scout training-set --format wasb` builds the set.** Clips and check games are chosen by the same code as for RF-DETR, with the same settings, so each side has the same games.
- **A sample is 3 reviewed frames in a row, cut at one place.** The window is 512 px wide at 1080p, in the shape of the network's input, so the ball isn't shrunk. The first window of each 3 frames holds the ball, and the other is anywhere. Each sample is a folder that WASB's own reader opens.
- **A frame has a ball if the label is inside the window.** Unlike RF-DETR's crops, a window may cut a ball: WASB learns the centre, not a box, and the benchmark's windows cut balls too.
- **The heat to learn and the loss are the authors':** a small spot around the ball, and the quality focal loss. The code is ours. The optimiser is Adam, with the learning rate divided by 10 after a third and two thirds of the epochs.
- **Half of the samples are mirrored,** at random in each epoch. Nothing else about the images is changed.
- **The weights kept are those of the epoch with the lowest loss on `valid/`.**
- **`scout train` sees from `set.json` which model to train.** WASB needs no training packages.
- **The settings are first values,** in the `wasb_training` section of `configs/default.yaml`. None was tuned.

## Consequences

### Positive
- E3 and E4 learn from the same games and are checked on the same ones.
- The weights depend on nobody's data but ours.

### Negative
- Few labels and a start from nothing may give weak weights. Then E4 says little about WASB itself.
- We don't know how the published weights were trained, so a difference from them has several possible causes.
- As for RF-DETR, a Colab session that ends early loses the training.

### Neutral
- If the user allows the published weights as a start, that needs a small task of its own.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Start from the published weights | The user hasn't decided, and the dataset behind them is for non-commercial research only. |
| Whole frames in the set, cut while training | Much more to upload, and the choice of windows couldn't be checked on the Mac. |
| Windows of 900 px, as in E2's first run | The ball gets smaller. `--config` can still ask for it. |
| New commands for WASB | The steps are the same, and two choices of clips could drift apart. |
