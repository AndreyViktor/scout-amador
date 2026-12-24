# ADR-019: Improve the ball tracker before the attack clips' rule

## Status
Accepted

## Date
2026-12-24

## Context
On the first full game scored against a list, the attack clips miss [the targets](../plans/attack-clips.md#how-we-judge-it) for goals and shots. Mostly, the detector scores the ball too low near the goals, or sees it too few times: [T003](../evidence/T003.md). Every looser rule we tried on that game that found more also left more video to watch.

The user's view is that the project needs a better ball tracker anyway. Possession, events and statistics all start from the ball ([ADR-013](013-first-deliverable.md)).

## Decision
- We work on the ball tracker next, starting with the offline path search in the `ball` stage (T204).
- The rule for attack clips and its settings stay as they are.
- After T204, the game of 2026-11-11 is scored again, next to T003's numbers.

## Consequences

### Positive
- The work serves every feature that needs the ball, not only the clips.
- The first step needs no labels and no training.

### Negative
- Until it pays off, the clips miss some goals and many shots.
- The path search can only choose among balls the detector already found. If that isn't enough, the next step is training, and the user has to review labels for it.

### Neutral
- The game of 2026-11-11 has been used to compare rules, so it can't be a holdout game.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Accept the clips as they are | They miss the targets, and the ball has to get better for everything else. |
| Count the area in front of the goal too | It finds more shots, but leaves [more than half of the game](../evidence/T003.md#would-another-rule-help) to watch. |
