# ADR-021: Review first the doubts that could change the most events

## Status
Accepted

## Date
2026-12-25

## Context
The review queue was in order of time. A person who stops partway would have spent that time on whatever came first, such as a short track that touches nothing, and not on the doubts that matter.

The queue has four kinds of doubt: events, stretches without the ball, tracks that may be one player, and short tracks. To put them in one order, they need one unit.

## Decision
**A doubt matters as much as the number of known events its answer could change.**

- **`event`:** 1. If a team is unknown, every unreviewed event that waits for that player's team, because one `team` correction reaches them all ([ADR-020](020-applying-corrections.md)). If both teams are unknown, the player with more such events counts.
- **`id_switch`:** the events of whichever of the two players has fewer. Those would go to the other's name.
- **`short_track`:** its player's events if the player is that track alone, else 0, since linking already said whose it is. Some of that player's events may still come from this track, so `why` says how many the player has (T408).
- **`ball_gap`:** 0. No event is known there, and guessing how many are hidden would turn a guess into a fact.

Ties go by kind (`event`, `ball_gap`, `id_switch`, `short_track`), then the longer one, in tenths of a second as shown, then the earlier one. The order of the rows is the rank, and a new column, `why`, says it in words.

## Consequences

### Positive
- The order can be counted and checked by hand, and there are no weights to tune.
- Someone who stops partway has answered what changes the tables most.

### Negative
- A long stretch without the ball comes after every doubtful event, though a chance may hide in it. `scout attacks` looks for goals and shots. T406, the first full review, will show if this order serves.
- Several events that wait for one team stay together at the top, until the team is given and the stages run again.
- Joining two tracks could also settle a team, and the count leaves that out.

### Neutral
- The same doubts are listed as before. `review` and `report` run again once for each game.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| A weight for each kind of doubt | Nobody has data to set the weights. |
| By kind only | An event that changes one row would tie with one that changes many. |
| Nearness to the goals | The goal regions belong to `scout attacks`, and `scout run` doesn't have them. |
| A column with the count or the position | Nobody reads one yet. The rows are already in order. |
