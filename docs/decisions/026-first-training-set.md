# ADR-026: The first training uses 50 bursts

## Status
Accepted. [ADR-030](030-ball-goal.md) replaces one point: the other 94 bursts no longer wait for the first result.

## Date
2026-12-25

## Context
The plan asked for all 144 one-second training bursts to be drafted and reviewed before the first training. 50 are [done](../evidence/2026-12-first-bursts.md#the-second-batch-and-the-tune-clips). The others would use the subscription's limit and the user's time, and nobody knows yet whether the detector needs them. The tune clips can tell, and the training waits for those anyway.

## Decision
- **E3 and E4 train first on the 50 reviewed bursts,** which cover every train game that could be cut.
- **The other 94 wait for the result.** They are drafted only if the tune clips show that the detector still misses balls that more labels could help with ([T121](../TASKS.md#m1-data)).
- **Everything else stays:** the training still waits for DP-03, and holdout games stay untouched.

## Consequences

### Positive
- The first trained detector comes sooner, and shows where labels are missing.

### Negative
- 50 bursts are few, and frames of one burst look alike. A weak result won't say by itself whether the model or the amount of labels is to blame.
- E3 and E4 may have to be trained twice.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Label all 144 first | It costs more of the limit and more review, without knowing if it helps. |
| Drop the other 94 | They are already cut, and may be needed. |
