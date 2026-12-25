# ADR-024: The moments to label are evenly spaced, whatever they show

## Status
Accepted

## Date
2026-12-25

## Context
[ADR-011](011-labels.md) wants training bursts spread over every train game, and 15 s clips for evaluation. Somebody or something has to choose the moments. If the detector chose them, or a person looking for good ones, the labels would favour balls that are easy to see. Then the model would train on what already works, and the scores would look better than they are.

## Decision
**`scout moments <game>` divides the game into as many equal parts as there are moments, and cuts the middle of each part.**

- **Only the game's length and frame rate, its place in the split, and the defaults count.** The command doesn't look at the pictures, the runs or the game's own settings.
- **A fixed amount for each game:** 4 one-second bursts in a train game, two 15 s clips in a tune or holdout game. The values are in `moments`, in `configs/default.yaml`.
- **The game must be in the registry under its date,** with its files in playing order. Without a registry the command stops, because a holdout game cut as train would be a mistake that nobody sees.
- **A moment stays, whatever it shows.** One without play or without a visible ball isn't replaced. Its frames are labelled hidden or out.

## Consequences

### Positive
- The same game gives the same moments on any machine, and a new game changes nothing for the others.
- The very start and end of a recording, where people gather, are never chosen.
- An interrupted run can simply be started again.

### Negative
- Some moments fall in a warm-up or a break, and cost review time for little.
- Changing an amount or a length moves the moments, so it has to be settled before the clips are cut.
- If a file is added to a game later, its moments move too.

### Neutral
- 4 bursts for each game come to somewhat more than [the roadmap](../roadmap.md#m1-data) needs. With 3 they would fall short.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Where the detector finds the ball, or doesn't | The labels would favour easy balls, or hard ones. |
| Random, with a seed or a hash | No gain over even spacing, and moments can fall close together. |
| By hand | Whoever chooses prefers clear play, and it takes time for every game. |
| One total shared among the train games | A new game would move the moments of all the others. |
