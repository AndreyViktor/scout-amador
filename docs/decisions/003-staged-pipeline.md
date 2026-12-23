# ADR-003: A set of stages with saved, versioned artifacts

## Status
Accepted

## Date
2026-12-22

## Context
The prototype did everything in one pass, so changing a team colour meant detecting the whole video again. On a full game, detection takes hours on the Mac.

## Decision
The pipeline is a set of stages. Each one reads the saved artifacts of earlier stages and writes its own.

- **Keys.** A run folder is named by a hash of the stage's version, its settings and the keys of the stages before it. A stage re-runs only when one of those changes, or when a stage before it ran again. How this works: [architecture.md](../architecture.md#how-caching-works).
- **One pixel pass.** Only `detect` reads the full video. It saves person boxes, ball candidates from the detector and from motion, and a small colour histogram of each player's torso. Every later stage works from those tables, on the CPU, without the video.
- **Chunks.** `detect` works in chunks and saves each one. An interrupted run resumes at the first missing chunk. Chunks overlap by a few frames for motion detection, and tracking runs afterwards over the whole game.

A new analysis is a new stage, not a change to an existing one. The runner is a small Python module.

## Consequences

### Positive
- Changing teams, tracking or event settings takes seconds.
- Memory stays flat, and chunks can later run on parallel workers.
- Footage can be removed once detection is done.

### Negative
- Changing the detector, motion or histogram settings still needs the footage.
- Old run folders pile up in `runs/` until someone deletes them.

### Neutral
- Rendering an overlay video is not a stage. It reads the video, but only when asked.

## Alternatives considered

| Option | Why rejected |
|--------|-------------|
| Airflow, Dagster or similar | More to operate than a solo project needs. |
| Keep one script and cache by hand | That is what the lab did, and stale results are easy to miss. |
