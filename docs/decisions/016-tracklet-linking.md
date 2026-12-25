# ADR-016: A later stage links broken tracks into players

## Status
Accepted

## Date
2026-12-22

## Context
ByteTrack gives several tracklets per person. Possession by player needs to know which ones belong together, although possession by team doesn't.

## Decision
An offline stage joins tracklets by position, time gap, team and torso colour, looking at the whole game. When it isn't sure, it leaves the tracklet unlinked and puts it in the review queue.

**Built.** The rule is a function, `link_tracklets` in `tracking/linking.py` ([check](../evidence/T210.md)). It joins two tracklets only when each is clearly the other's best partner. On a tie, a missing colour, or a chain that would mix two teams, it joins nothing and returns the pair as a doubt. It never puts the two parts of a cut tracklet in one player ([ADR-022](022-cut-by-colour.md)).

The `linking` stage runs it after `teams` ([check](../evidence/T211.md)) and saves two tables: `tracklet_players`, with each tracklet's player, and `link_doubts`, with the pairs it wasn't sure about. The doubts are the review queue's `id_switch` items. They replaced an older guess, which called any two tracks that ended and started nearby "probably the same player", and so repeated the joins or contradicted them. Possession and events go by linked player ([check](../evidence/T212.md)). A doubt isn't a join: its two tracklets stay two players.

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
