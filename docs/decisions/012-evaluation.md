# ADR-012: Held-out games and field zones decide

## Status
Accepted

## Date
2026-12-22

## Context
Frames of one game look alike, so a random split would flatter a model. An average over the pitch would hide that far balls are almost never found.

## Decision
Games are split into train, tune and holdout before any labelling. Every ball result is reported per field zone. A new model or tracker goes in only if it wins the benchmark in [evaluation.md](../evaluation.md), and the holdout games are used once, for the final score.

## Consequences

### Positive
- Scores say something about games the model hasn't seen.
- A gain near the camera can't hide a loss far away.

### Negative
- Ten games are not available for training.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Random split of frames | Near-copies would end up on both sides. |
