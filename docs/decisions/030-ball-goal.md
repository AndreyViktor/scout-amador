# ADR-030: The ball goal for M3, and three trainings whatever the first one gives

## Status
Accepted. Replaces one point of [ADR-026](026-first-training-set.md): the other 94 bursts no longer wait for the first result.

## Date
2026-12-29

## Context
DP-03 asked for the ball recall that ends M3, set from [M2's numbers](../evidence/T206.md). Nobody has measured yet how good the ball must be for possession and events to be right. The product probably needs more than this goal. The user sees a larger risk on the other side: training the ball for months, without knowing whether it is what holds the results back.

## Decision
**The goal,** after tracking, by [the hit rule](../evaluation.md):

| Measure | At least |
|---|---|
| Recall | 75% |
| Precision | 75% |
| Recall in the worst zone | 55% |
| Recall in the worst game | 60% |

- **It says when to move on to possession and events.** It isn't the product's goal, nor what the first training must reach.
- **There are three trainings, and all three are done, even if an earlier one meets the goal:** E3, E4, and then the better of the two on more reviewed bursts.
- **After the third we move on with the best one.** If it is below the goal, the gap is written down as a known gap. We come back to the ball when the numbers of possession or events show that it is the limit.
- **It isn't lowered because a training fell short.** It can change if possession turns out to need more or less, in a new ADR with the reason. Once it is met, a higher one is set for the next version.
- The trainings are compared on the tune games. The holdout games are scored once, at the end.

## Consequences

### Positive
- The work on the ball has an end, whatever the results are.
- The third training shows whether more labels help.

### Negative
- The numbers are a judgement, not derived from what possession needs.
- The other 94 bursts have to be drafted and reviewed, even if the first two trainings are good enough.
- M3 can end with a ball below the goal.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| No goal until the results are in | Whatever comes out would tend to look good enough. |
| A goal at the level of a finished product | Nobody knows that level yet, and the ball would hold everything else back. |
| Stop at the first training that meets the goal | The user prefers to do all three. |
| Train until the goal is met | It has no end. |
