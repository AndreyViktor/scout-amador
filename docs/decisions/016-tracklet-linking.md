# ADR-016: A later stage links broken tracks into players

## Status
Accepted

## Date
2026-12-22

## Context
ByteTrack gives several tracklets per person. Possession by player needs to know which ones belong together, although possession by team doesn't.

## Decision
An offline stage joins tracklets by position, time gap, team and torso colour, looking at the whole game. When it isn't sure, it leaves the tracklet unlinked and puts it in the review queue.

**Partly built.** The rule exists as a function, `link_tracklets` in `tracking/linking.py` ([check](../evidence/T210.md)). It joins two tracklets only when each is clearly the other's best partner. On a tie, a missing colour, or a chain that would mix two teams, it joins nothing and returns the pair as a doubt. No stage uses it until T211, which adds the table and sends the doubts to the review queue.

The starting point was the last part of two scripts that Opus wrote at low effort. They are in the lab, under `output/opus_5_6/*/scripts/link.py`.

## Consequences

### Positive
- Player statistics become possible without a heavier tracker.
- It uses the saved torso histograms, so it needs no video.

### Negative
- A wrong join mixes two people's statistics, so it has to be careful.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| A tracker with re-identification | See [ADR-008](008-bytetrack.md). |
| Link by hand | Too much work for a full game. |
