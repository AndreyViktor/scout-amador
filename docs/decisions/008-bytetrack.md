# ADR-008: ByteTrack for players, behind the stage contract

## Status
Accepted

## Date
2026-12-22

## Context
Players have to be followed from frame to frame. ByteTrack worked in the prototype with settings loosened for small, far-away players.

## Decision
We use ByteTrack from the `trackers` package (Apache-2.0). It doesn't look at appearance and breaks tracks often, as [the Opus tests](../evidence/2026-12-opus-drafting.md) showed on tabela. So its output counts as tracklets, not players. [ADR-016](016-tracklet-linking.md) covers joining them.

## Consequences

### Positive
- Already tuned, fast, and runs on the CPU.
- Replaceable: later stages only see the `tracklets` table.

### Negative
- One player usually has several tracklets.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| A tracker with appearance features | Slower, needs pixels, and vests look alike. Linking offline can use the whole game instead. |
