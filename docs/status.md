# Status

**Milestone:** the first feature, [attack clips](plans/attack-clips.md). M0 finished on 2026-12-22. Every task and its state is in [TASKS.md](TASKS.md).

## Done in M0

- The repo, the docs, and decisions 001–016.
- Decided on 2026-12-22: the players consent to the footage being used, and attack clips are the first feature ([ADR-013](decisions/013-first-deliverable.md)).
- The prototype ported to eight cached stages, with the `scout` command.
- The lab's three clips, clip01's labels, and three model drafts copied into `data/`.
- The benchmark matches the lab exactly, and the ported rules match the prototype: [results](evidence/2026-12-detector-benchmark.md#parity-of-this-engine).
- clip01 runs from start to finish, and resumes after a lost chunk: [first runs](evidence/2026-12-engine-first-runs.md).

## Done for attack clips

- `scout mark-goals`, `scout attacks` and `scout review-clips`: steps 1 to 4 of [the plan](plans/attack-clips.md#steps).
- One full half of a game, with every clip labelled by the user: [what the clips show](evidence/2026-12-attack-clips.md#what-the-clips-show).
- `scout score-attacks`, which scores a game's clips against a list of its goals and shots: [check](evidence/T001.md).
- A full game scored against the group's own sheets. The targets aren't met, mostly because the detector scores the ball too low near the goals: [what was missed](evidence/T003.md).
- Decided from the first half: mark only the goal mouths, not the area in front of them.

## Done for games in several files

- `scout games add` takes a game's files in playing order. Detection, goal marking and the overlay read them as one timeline: [check](evidence/T101.md).
- Attack clips and label frames too, including a clip that starts in one file and ends in the next: [check](evidence/T102.md).

## Done for training data (M1)

- `scout draft` lets Opus draft the ball labels of clips. Only tried with a fake `claude` so far: [check](evidence/T111.md).
- `scout export` writes a clip's reviewed ball labels as COCO, for box detectors: [check](evidence/T115.md). Every ball gets [the same box](decisions/018-ball-box.md).
- `scout export --format wasb` writes the same labels for WASB: [check](evidence/T116.md). WASB's own reader opens the folder. Nothing has been trained on it yet.

## Done for the ball tracker (M2)

- `scout bench` scores the tracker too, with the share of frames where it says "unavailable". Today's baseline has [a score on clip01](evidence/T202.md).
- The offline path search exists as a function, `best_path`. On clip01 it beats the baseline, except in the air: [check](evidence/T203.md). The `ball` stage doesn't use it yet.
- The rule that links broken tracks exists as a function, `link_tracklets`: [a rough check](evidence/T210.md). No stage uses it yet.

## Done for the final score (M3)

- `scout score-possession` scores who had the ball, by team and by player, against labels a person writes: [check](evidence/T311.md). No game has possession labels yet: that is T312.

## Done for upkeep

- `scout clean` lists the run folders that no current run uses, and removes them only with `--remove`: [check](evidence/T901.md). It hasn't removed anything in `data/` yet.

## Done for the GPU (M1)

- `scout speed` times batches, half precision and TensorRT, and how long the detector waits for frames: [check](evidence/T117.md). It has only run on this Mac's CPU. TensorRT has never been built.

## Next step

- **The user:** T004, deciding from [T003's numbers](evidence/T003.md): good enough, change the rule, or start on the ball tracker.
- **Claude:** T204, putting the path search in the `ball` stage, the next step of the ball tracker. It doesn't depend on T004. For linking, T211 comes next: the stage and its table. [Flexus](flexus.md) does the coding tasks.
- **The user, for M1:** T118, renting an L4 for [the speed test](evidence/T117.md#for-t118). And T112, allowing a few test drafts on the Claude subscription. [The command](evidence/T111.md#for-t112) needs another `--name`.

## Pending decisions

They are in [CLAUDE.md](../CLAUDE.md#pending-decisions). None blocks attack clips.

## Known gaps

| Gap | Task |
|---|---|
| Attack clips miss some goals and more than half of the listed shots: [numbers](evidence/T003.md) | T004, T204 |
| Attack clips have only been tried at one venue, as far as we know | None yet |
| Footage must be on a local drive. The 2026 games were copied from OneDrive by hand | T105 |
| The labels have no backup: the only copy is on the external drive | None yet |
| Not in the CLI yet: `clip` | T108 |
| `scout draft` has never run the real `claude` | T112 |
| Nothing has run on Linux or CUDA. The lockfile covers it, untested | T118 |
| The `ball` stage still picks the strongest candidate in each frame, without looking around it | T204 |
| Motion candidates are saved but not used | T205 |
| Broken tracks aren't linked, so a player can seem to pass to themselves. The rule exists, but no stage uses it | T211, T212 |
| No training notebook yet | T301, T305 |
| Corrections cover ball and clip labels only | T404, T405 |
| Only the servers behind the web pages have tests. The pages themselves are checked by hand | None yet |

## Known problems

None open.
