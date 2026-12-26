# ADR-027: The ball detector trains on crops from train games, with one command

## Status
Accepted

## Date
2026-12-26

## Context
E3 trains RF-DETR Small on [the first 50 bursts](026-first-training-set.md), on Colab ([ADR-010](010-compute.md)). The ball is a few pixels wide in a 1080p frame, and shrinking the frame to the model's input loses it. The trained weights must serve both ways of looking that E3 compares: one full-width pass, and overlapping tiles.

The Mac has the registry that says which games are train. Colab doesn't, and without a registry nothing is refused.

## Decision
- **The set is built on the Mac,** by `scout training-set`, from train games only. `scout train` takes only a folder with the `set.json` that command writes, so what it learns from has been through the split's rule. Clips outside the split, such as clip01, are left out too.
- **Square crops at the frame's own scale,** 640 px at 1080p, resized to 576 px for training. With rfdetr's own changes of scale, that covers the size a ball has in both ways of looking.
- **One frame in three, two crops each.** Frames of a burst look alike. The first crop holds the ball, at a random place in it. The other is anywhere, so many have no ball.
- **A crop holds the whole ball or none of it,** with room around the box. Every box has one size ([ADR-018](018-ball-box.md)), and a ball near the camera is larger than its box.
- **Seven train games check the training,** and give nothing to learn from. They are the first by the hash of the date, as in [ADR-023](023-game-split.md). They only choose which epoch's weights are kept.
- **`scout train` does the training, and the notebook only calls it.** The same code can be tried on the Mac.
- **Colab installs from the lockfile,** in an environment of its own. Plain `pip` would ignore the override in `pyproject.toml` and bring a second OpenCV that overwrites ours.
- **Footage goes to the Colab session's own disk,** not to Google Drive. The code goes as a zip too, so Colab needs no access to the repo.
- **The settings are first values,** in the `training` section of `configs/default.yaml`. None was tuned.

## Consequences

### Positive
- Tune and holdout games can't reach a training by mistake.
- Weights come with their settings, clips, versions and hash, in `training.json`.

### Negative
- If Colab disconnects, the training is lost: nothing is saved outside the session.
- The weights know the ball only. `scout run` with them finds no people. T310 has to solve that before they can be the default.
- With few games on each side, the choice of epoch is noisy.

### Neutral
- A new labelled train game can change which games check the training. Each set says which ones it used.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Train on whole frames | The ball almost disappears at the model's input size, and a larger input needs much more memory. |
| Check the training on the tune games | They choose between models later. Using them here too would favour these weights. |
| Build the set on Colab | It would need the registry and whole clips there, and nothing would refuse a wrong game. |
| Put the training code in the notebook | It couldn't be tested, and would drift from the package. |
| Save to Google Drive as it trains | Footage and what comes from it goes only to Claude and to GPUs we rent. |
