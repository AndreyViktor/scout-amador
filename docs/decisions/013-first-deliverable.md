# ADR-013: Ball and possession are the foundation; attack clips are the first feature

## Status
Accepted

## Date
2026-12-22

## Context
Every feature needs the ball. Knowing where it is, or which team has it, is a technical result and not something players use. So the first feature should be the simplest one that can be built on it.

## Decision
- **Foundation:** the ball's position over a full game, then possession, with unknown stretches marked.
- **First feature:** attack clips. For a full game, cut a short clip each time the ball gets near a goal. The plan is [attack-clips.md](../plans/attack-clips.md).

## Consequences

### Positive
- It needs no player identities, no calibration and no possession, only the ball and two goal areas marked per video.
- It can miss the ball in some frames and still catch the attack.
- Whoever logs goals can watch the clips instead of the whole game.

### Negative
- An attack where the ball is never seen near the goal is missed.
- "Near the goal" is not "a shot": some clips will show nothing worth watching.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Team possession | Needs reliable teams, and the ball seen most of the time. |
| Player statistics | Need all of that, plus each player followed through the whole game. |
| Distance and heatmaps | Need calibration, which hasn't been started. |
