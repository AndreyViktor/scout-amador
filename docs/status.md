# Status

**Milestone:** M0 Foundation, finished on 2026-12-22. Next is the first feature, attack clips ([roadmap](roadmap.md)).

## Done in M0

- The repo, the docs, and decisions 001–016.
- Decided on 2026-12-22: the players consent to the footage being used, and attack clips are the first feature ([ADR-013](decisions/013-first-deliverable.md)).
- The prototype ported to eight cached stages, with the `scout` command.
- The lab's three clips, clip01's labels, and three model drafts copied into `data/`.
- The benchmark matches the lab exactly, and the ported rules match the prototype: [results](evidence/2026-12-detector-benchmark.md#parity-of-this-engine).
- clip01 runs from start to finish, and resumes after a lost chunk: [first runs](evidence/2026-12-engine-first-runs.md).

## Next step

Attack clips are built (steps 1 to 4 of [the plan](plans/attack-clips.md)). Step 5: run one full game and score it against its list of goals and shots. It waits for the game and the list from the user.

After that, M1 starts with the OneDrive adapter: install `rclone`, and test cutting a clip through `rclone serve http`.

## Pending decisions

They are in [CLAUDE.md](../CLAUDE.md#pending-decisions). None blocks attack clips.

## Known gaps

| Gap | What to do | When |
|---|---|---|
| The ball baseline picks the strongest candidate in each frame, without looking around it | Offline search, E1 | M2 |
| Motion candidates are saved but not used | E1 | M2 |
| Broken tracks aren't linked, so a player can seem to pass to themselves | Linking stage | M2 |
| Attack clips have only been tried on two short clips | Score a full game | Now |
| Not in the CLI yet: `clip`, `draft`, `export` | Build them | M1 |
| A game must be one local file | Several files per game | M1 |
| No training notebook yet | Write it once there are labels to train on | M3 |
| Corrections cover ball labels only | Corrections to events and teams | M4 |
| Nothing has run on Linux or CUDA. The lockfile covers it, untested | The L4 speed test | M1 |
| Old run folders are never cleaned up | A command to remove them | When disk space matters |

## Known problems

None open.
