# ADR-009: Storage behind an interface, games from OneDrive

## Status
Accepted

## Date
2026-12-22

## Context
The recordings live in OneDrive. This Mac had 23 GB free when we decided, and no OneDrive sync, so mirroring the folder is not an option.

## Decision
Footage comes through a storage interface with a OneDrive adapter, which is **not built yet** (milestone M1).

- The adapter fetches one game with `rclone`, ffmpeg cuts the clips, and the local copy is removed. On a full-game run it is removed only once every detect chunk is saved.
- Cutting clips through `rclone serve http` is tested first, because it may avoid downloading whole games.
- GoPro splits long recordings, so a game is an ordered list of files on one continuous timeline.
- Clips are re-encoded at high quality and a constant 30 fps, so cuts are exact. Each records its game and start time.
- Footage never goes into git, for privacy and size.

An S3-compatible store comes later. Which one is DP-04 in [CLAUDE.md](../../CLAUDE.md).

## Consequences

### Positive
- The engine doesn't care where a game is stored.
- `rclone` already handles OneDrive sign-in and transfers.

### Negative
- A game has to be fetched before it can be analysed.

### Neutral
- Until the storage interface exists (T105), the engine reads local files only. Clips and label frames still need a game in one file (T102).

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Sync the OneDrive folder | Not enough disk space. |
| Call the OneDrive API ourselves | Sign-in and resumable transfers are work `rclone` has already done. |
