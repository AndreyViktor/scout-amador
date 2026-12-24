# ADR-018: One fixed square box around each ball label

## Status
Accepted

## Date
2026-12-24

## Context
RF-DETR and other box detectors train on boxes. Our labels hold the ball's centre and whether it can be seen, but not its size ([ADR-011](011-labels.md)). So `scout export` has to choose a box.

We judge a ball detector by its centre, with the [hit rule](../evaluation.md), not by how well its box fits.

## Decision
- **The box** is a square centred on the label, the same size for every ball. Its side is `export.ball_box_px`, in pixels at 1080p, scaled to the frame height. The default is in `configs/default.yaml`.
- **The default** lies between the usual size of the stock detector's boxes on clip01 and in our 1080p games: [the check](../evidence/T115.md#the-size-of-the-box). It leaves room for a label that is a few pixels off.
- **At the edge** of the image the box is not cut, so its centre stays on the label.
- **Images without a box** are only frames a person reviewed as `hidden` or `out`. A frame nobody settled is left out, because a missing box tells the detector that there is no ball.

## Consequences

### Positive
- Every reviewed visible ball can be used, including the far and high ones that detectors miss.
- Nothing in the export claims a size that somebody measured.

### Negative
- The box is loose around far balls and tight around near ones, and a trained model's boxes will say little about the ball's real size.
- Mean average precision against these boxes would mislead. Keep judging models by the hit rule.

### Neutral
- Another camera or resolution may need another size. That is a setting, and exporting again is quick.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| The stock detector's own box where it found the ball | Most labelled balls in clip01 have none. Mixing two kinds of box would look like a real difference in size. |
| A size that grows towards the camera | It needs a fit for each camera, and we have reviewed labels of one clip only. A ball in the air breaks it too. |
| Labelling the size by hand | More work on every frame, for something the hit rule doesn't use. |
