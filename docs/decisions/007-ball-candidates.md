# ADR-007: Ball detection hands over a list of candidates

## Status
Accepted

## Date
2026-12-22

## Context
The prototype kept the detector's top ball in each frame and threw the rest away. On clip01 the ball was often among the lower-ranked candidates: [ball experiments](../evidence/2026-12-ball-experiments.md).

## Decision
Ball detection and ball tracking meet at one table of candidates: `frame, x, y, score, source`. Box detectors, heatmap models and motion detection can all write to it.

The tracker filters the list by score, pitch area and fixed look-alikes such as ceiling lights, then caps it per frame (`ball.max_candidates`). The benchmark reports how many reachable balls the filters and the cap lose.

## Consequences

### Positive
- A new kind of detector is a new `source`, with no change to tracking.
- The tracker can recover a ball the detector ranked low.

### Negative
- More rows to store and search.
- Scores from different sources can't be compared directly. The tracker has to allow for that.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| One ball per frame | It throws away balls the detector did find. |
