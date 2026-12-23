# ADR-005: Every record says how sure we are

## Status
Accepted

## Date
2026-12-22

## Context
The product's promise is auditable numbers. The PRD asks to separate detected, inferred, reviewed and unavailable, and never to show a number without its origin.

## Decision
Every table that states something about the game has a `state` column with one of `detected`, `inferred`, `reviewed` or `unavailable`. Their meanings are in the [glossary](../glossary.md).

What people change goes into an append-only log, `corrections.jsonl`, with the values before and after.

## Consequences

### Positive
- Any number can be traced to how it was obtained.
- The log is both the audit trail and future training data.

### Negative
- Every stage has to carry the state through.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| A single confidence number | It can't tell a weak detection from a guess, or a guess from a reviewed fact. |
| Overwrite with the corrected value | It loses what the model got wrong, which is what we want to learn from. |
