# ADR-016: A later stage links broken tracks into players

## Status
Accepted

## Date
2026-12-22

## Context
ByteTrack gives several tracklets per person. Possession by player needs to know which ones belong together, although possession by team doesn't.

## Decision
An offline stage joins tracklets by position, time gap, team and torso colour, looking at the whole game. When it isn't sure, it leaves the tracklet unlinked and puts it in the review queue.

**Not built yet** (M2). Both Opus runs at low effort wrote offline linking of their own, and those scripts are the starting point. They are in the lab, under `output/opus_5_6/*/scripts/link.py`.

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
