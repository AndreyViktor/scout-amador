# ADR-006: RF-DETR for players, and as the first ball detector

## Status
Accepted

## Date
2026-12-22

## Context
YOLO from Ultralytics is under AGPL-3.0, which would force a hosted product to publish its source or buy a licence. We compared stock models on our own labelled clip: [detector benchmark](../evidence/2026-12-detector-benchmark.md).

## Decision
Players and the ball have separate detectors, even while both use the same model. RF-DETR Small does both for now: it is Apache-2.0, and it had the best ball recall of the stock models. `ultralytics` is not a dependency.

The ball detector can be replaced only by a permissively licensed model, and only by winning the benchmark ([ADR-012](012-evaluation.md)).

## Consequences

### Positive
- No licence problem in a commercial product.
- The ball detector can change without touching player tracking.

### Negative
- RF-DETR is slower than YOLO on the Mac.
- No stock model is good enough for the ball. We have to train one.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| YOLO11 or YOLO26 | AGPL-3.0, and lower ball recall on our clip. |
| RF-DETR Medium | Fewer false balls but lower recall, and slower. |
