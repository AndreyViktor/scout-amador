# ADR-011: Our own label tool, one draft format, and bursts for training

## Status
Accepted

## Date
2026-12-22

## Context
Training the ball detector needs labelled frames from our own games. Models can draft them, but each test run invented its own table layout, and one skipped every other frame.

## Decision
- **Tool.** Our browser tool labels the ball: its position and whether it can be seen.
- **Drafts** come in through one importer with a [fixed format](../stage-contracts.md#draft-import). It needs a row for every frame and rejects anything else.
- **Interpolated positions are not labels** until a person has reviewed them. The tool shows them first.
- **Training labels** are bursts of about one second spread over every train game, [evenly](024-moments-to-label.md). Temporal models need consecutive frames, but neighbours add little variety. Box detectors train on a subsample. The first training uses [50 of them](026-first-training-set.md).
- **Evaluation clips** are 15 seconds, labelled on every frame.
- **Export:** COCO for box detectors, and frame, x, y, visibility for WASB. COCO is built, with the box of [ADR-018](018-ball-box.md). WASB has one reader per public dataset and no format of its own. We write the layout of its tennis reader, because it takes `.jpg` files and has a column for visibility: [layout](../stage-contracts.md#export).

## Consequences

### Positive
- Any model can draft, as long as it writes the format.
- The label set covers many games instead of a few long stretches.

### Negative
- We maintain a label tool.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Streamlit, Gradio or a Next.js review app | The tool we built is faster for frame-by-frame work and needs no framework. |
| Label whole clips for training | 4,000 frames in a row cover only 133 seconds of play. |
