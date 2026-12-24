# ADR-007b: Ball tracking looks at the whole sequence

## Status
Accepted

## Date
2026-12-22

## Context
We analyse recordings, so nothing has to happen in real time. The ball disappears behind players and against the roof, and what happens afterwards says a lot about where it was.

## Decision
The ball tracker searches for the best path through all candidates, forward and backward. It must be able to answer "unknown". The search is vectorised with NumPy, and Numba comes in only if a full game proves too slow.

**Partly built.** The search exists as a function, `best_path` in `tracking/ball_path.py` ([check](../evidence/T203.md)). The `ball` stage still runs the prototype's baseline, the strongest candidate in each frame, until T204. Measuring the search with motion and the roof crop is experiment E1 in [roadmap.md](../roadmap.md).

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
