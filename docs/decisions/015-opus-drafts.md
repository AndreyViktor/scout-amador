# ADR-015: Opus 5.6 drafts clips, and a person reviews them

## Status
Accepted

## Date
2026-12-22

## Context
Drafting labels by hand is slow. Two frontier models were tested on our clips: [the Opus tests](../evidence/2026-12-opus-drafting.md).

## Decision
Opus 5.6 at low effort drafts short clips, and a person reviews every draft. It runs on the Claude subscription, with no charge per run. It is not used for full games, which would take far too long.

We look at this again if the subscription ends, its limits get in the way, or a Codex subscription makes a fair benchmark possible.

## Consequences

### Positive
- As good as Astra 6.3 or better on the one clip both analysed.
- The importer's format hides which model drafted, so switching touches nothing else.

### Negative
- We don't know yet how much of the subscription limit a clip uses.
- Clips leave the machine. The players consent to that: [privacy](../risks-and-hypotheses.md#privacy).

### Neutral
- `scout draft` does it: [how](../stage-contracts.md#drafting).

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Astra 6.3 through an API key | Paid per use, with no better result. |
| A frontier model for full games | Hours of run time and a high list price per game. |
