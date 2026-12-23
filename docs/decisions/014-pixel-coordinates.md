# ADR-014: Coordinates are pixels for now

## Status
Accepted

## Date
2026-12-22

## Context
Distance, speed and heatmaps need positions on the pitch in metres. That needs lens correction and a homography for each game, and neither has been started.

## Decision
All tables use pixels of the source video. A later calibration stage will add pitch coordinates as new tables. Until then, distances that must not depend on where a player stands are measured in player heights.

## Consequences

### Positive
- We can work on the ball now.

### Negative
- No distance, speed or heatmap until calibration exists.
- "Near" means something slightly different at each end of the pitch.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Calibrate first | It doesn't help find the ball, which is what limits everything else. |
