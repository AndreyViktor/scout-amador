# ADR-020: Corrections point at a time and place, and are an input of the stages

## Status
Accepted

## Date
2026-12-24

## Context
A person will answer the review queue: this was a turnover, that is no event, this player is red. The answers go in `corrections.jsonl` ([ADR-005](005-provenance.md)), and have to hold when the stages run again.

Tracklet and player numbers can't carry them. They change whenever tracking or linking runs again, and would then name someone else. The rules can also stop finding an event that a person confirmed.

## Decision
- **A correction points at a person by time and place:** the centre of their box at an analysed frame, in source pixels ([ADR-014](014-pixel-coordinates.md)). Each run looks up who is there.
- **It is an input of the stage that writes the table.** `teams` applies the team lines and `events` the event lines. Those lines are part of the stage's run key, only when there are some.
- **The person wins over the rules.** An accepted or corrected event is `reviewed` and stays, even if a new run finds no candidate there. It replaces every candidate that overlaps it.
- **A rejected event leaves `events`.** The rejection removes only candidates between the same two people, so a different event in those seconds stays as a doubt.
- **A place where nobody is tracked isn't guessed.** A team correction then changes nothing in that run, and an event has a null player. The run says so.

The format is in [data-model.md](../data-model.md#labels).

## Consequences

### Positive
- Later stages always see one corrected table, and caching stays right.
- An answer never redoes detection.
- What the model said isn't lost: it is in `before`, and in the earlier run folder.

### Negative
- A corrected team reaches one tracklet. If the track breaks in a new run, the other pieces get it only through linking.
- A reviewed event hides a new candidate that overlaps it, even one that lasts much longer.
- Scores of a game with team corrections favour the engine.
- Every batch of answers leaves old run folders behind, until `scout clean`.

### Neutral
- The `events` key changed once, because the stage now reads `players` and `linking` too.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Point at tracklet or player numbers | They mean other people after the next tracking or linking. |
| Patch the tables after the run | Later stages would have used the uncorrected ones, and the cache wouldn't know. |
| Keep a rejected event, with a special type | Everything that counts `events` would have to know to skip it. The log keeps the answer. |
| Drop a reviewed event when the rules no longer find it | A change of settings would undo a person's work. |
