# ADR-007b: Ball tracking looks at the whole sequence

## Status
Accepted

## Date
2026-12-22

## Context
We analyse recordings, so nothing has to happen in real time. The ball disappears behind players and against the roof, and what happens afterwards says a lot about where it was.

## Decision
The ball tracker searches for the best path through all candidates, forward and backward. It must be able to answer "unknown". The search is vectorised with NumPy, and Numba comes in only if a full game proves too slow.

**Built.** The search is `best_path` in `tracking/ball_path.py` ([check](../evidence/T203.md)), and the `ball` stage runs it ([check](../evidence/T204.md)). A filled position is `inferred`, and gives nobody possession.

**Fewer looks per second.** A sighting earns its score once per look, but starting a path has one price, set for every frame. `scout attacks` looks at only some frames, so it divides that price by the number of frames from one look to the next. Without this, short visits to a goal were dropped.

**Motion.** The search can use motion blobs too. Each is worth the fixed `ball_path.motion_worth`, well below any sighting of the detector, so blobs mostly carry the ball between sightings ([ADR-007](007-ball-candidates.md)). On clip01 this [finds a little more and is wrong much more often](../evidence/T205.md), so the default is still the detector only.

Measuring it on the tune clips, with and without the roof crop, is what is left of experiment E1 in [roadmap.md](../roadmap.md).

## Consequences

### Positive
- It uses the future to settle doubtful moments.
- It bridges short gaps, and leaves long ones open.

### Negative
- It can't be reused for live analysis.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| A causal Kalman filter | It only knows the past, which is a limit we don't have. |
| Always give a position | An invented position becomes a false touch, and then a false event. |
