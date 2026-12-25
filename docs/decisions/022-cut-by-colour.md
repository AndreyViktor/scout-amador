# ADR-022: A stage of its own cuts a tracklet where the shirt changes colour

## Status
Accepted

## Date
2026-12-25

## Context
When two people cross, ByteTrack can go on with the wrong one. The tracklet then holds two people, its team is voted over both, and linking can only join whole tracklets. On two clips [the shirt colour showed most of these changes](../evidence/T213.md).

## Decision
**A new stage, `cuts`, runs between `players` and `teams`.** It cuts a tracklet where the share of votes for some team differs most before and after, if the difference and the seconds of votes on each side are large enough, and looks again inside each part. The first part keeps the number, and later ones get new numbers. Every later stage reads the cut `tracklets`. The table `cuts` says where each cut is.

- **Its own stage,** because [ADR-003](003-staged-pipeline.md) asks for one for a new analysis. A colour setting then doesn't redo tracking, and the uncut tracklets, which the user's list of who is who was made on, stay saved and in use.
- **By the team vote of each box,** the same one `teams` uses, because a change of vote is what makes a tracklet's team wrong.
- **Linking never puts the two parts of a cut in one player.** The user decided this on 2026-12-25, after [the first numbers](../evidence/T216.md#every-cut). Each part can still be joined to any other tracklet, and the forbidden pair is neither a rival nor a doubt. If a third tracklet would bring both parts together, every join between them is broken and saved as a doubt. A first and a third part may be joined: the first person may have come back.

## Consequences

### Positive
- Each part has its own team and player, and most changes of person are gone on both clips: [numbers](../evidence/T216.md).
- It uses the saved torso histograms, so it needs no video and no new detection.

### Negative
- A wrong cut splits one person in two for good: [what it costs](../evidence/T217.md).
- A cut makes new ends in the middle of a crossing, and linking can join them to someone else nearby: [why](../evidence/T217.md#why-a-cut-makes-other-wrong-joins).
- A change between two players of one team is never found.
- `black` also matches shade, so in a game with a dark team a change of light can look like a change of shirt.

### Neutral
- The next `scout run` of each game redoes everything from `teams` on once, except `ball`. Detection and tracking aren't redone.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| A step inside `players` | A colour setting would redo tracking, and the run behind the user's list would be replaced. |
| Compare the raw colour histograms | Light and pose change them too, and it would need a new limit. The vote was already tried on both clips. |
| Link the parts like any other tracklets | It was built that way first. Linking joined some right cuts again, so the player still mixed two people. |
| Ask for two known equal teams to join a part of a cut | It loses right joins and stops few wrong ones: [check](../evidence/T217.md#why-there-is-no-other-rule). |
| A tracker with re-identification | See [ADR-008](008-bytetrack.md). |
