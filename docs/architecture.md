# Architecture

## Context

```mermaid
flowchart LR
  cam[GoPro recording] --> store[(OneDrive)]
  store -. M1 .-> ws[Game workspace<br/>data/games/id]
  ws --> engine[scout run]
  engine --> tables[Tables and review queue]
  tables --> person[Reviewer]
  person -->|corrections| ws
  ws -->|clip frames| opus[Opus 5.6]
  opus -->|scout draft| ws
  tables -. later .-> app[App]
```

Dotted lines are not built yet.

## Stages

Each box is a stage that reads saved tables and writes its own. Only `detect` reads the full video.

```mermaid
flowchart TD
  video[/source video/] --> detect
  detect --> players
  detect --> teams
  detect --> cuts
  players --> cuts
  cuts --> teams
  detect --> linking
  cuts --> linking
  teams --> linking
  detect --> ball
  cuts --> possession
  teams --> possession
  linking --> possession
  ball --> possession
  cuts --> events
  linking --> events
  possession --> events
  log[/corrections.jsonl/] --> teams
  log --> events
  events --> review
  cuts --> review
  linking --> review
  ball --> review
  teams & ball & possession & events & review --> report
  ball -. scout attacks .-> attacks
```

What each stage reads, writes and does is in [stage-contracts.md](stage-contracts.md). The tables are in [data-model.md](data-model.md).

## How caching works

- **Key.** A stage's run folder is named by a hash of its name and version, the settings it declares, and the keys of the stages it reads. `detect` also includes the fingerprints of the video's files, in order, saved when the game was added, so the files themselves aren't needed to check. `teams` and `events` include the lines of `corrections.jsonl` of their own kind, if there are any. So an answer redoes only the stage that applies it and what follows, never `detect`.
- **Run id.** Each time a stage really runs, its manifest gets a new run id and records the run ids it was built from.
- **Up to date** means three things: the manifest exists, every output file is there, and the recorded run ids are still the current ones.
- **So:** changing `teams` re-runs `teams` and what follows it. Deleting an output re-runs its stage and what follows it. Going back to earlier settings is free while the old folder is still there, which is until someone runs [`scout clean --remove`](stage-contracts.md#cleaning).
- **Crashes.** Tables are written through a temporary file, and the manifest comes last. A stage without a manifest isn't done. `detect` keeps its finished chunks; other stages start clean.
- **Raise a stage's `version`** when its code changes what it produces. Nothing does this for you.

Reasons: [ADR-003](decisions/003-staged-pipeline.md).

## The dependency rule

Modules import `core` and their own libraries, never each other. Only `pipeline/` and `cli/` combine modules, and `pipeline/` never imports `cli/`. [`tests/test_architecture.py`](../tests/test_architecture.py) checks this.

## Modules

| Module | Holds | Still to come |
|---|---|---|
| `core/` | Vocabulary, settings, table schemas, polygon tests | |
| `video/` | Probe, frame reader, H.264 writer, constant-rate conversion, cutters for attack clips and for label clips | |
| `detection/` | The detector interface, RF-DETR, model specs, roof crop, overlapping tiles, WASB for the benchmark only, trained weights, the training of RF-DETR and of WASB, and batches, half precision and TensorRT for the speed test | |
| `motion/` | Ball candidates from frame differences | |
| `tracking/` | Player tracklets, cutting them by shirt colour, ball candidate filters, offline ball search and the linking rule | |
| `teams/` | Torso histogram, colour vote, mean colour of a tracklet | |
| `events/` | Possession, candidate events, attacks | |
| `review/` | Review queue, corrections log and its format, label tool, goal marking, clip review, doubt review, and the videos made while a page is open | |
| `labels/` | Label store, draft importer, drafting with Claude, export to COCO and to WASB, choosing training crops and WASB's windows | |
| `evaluation/` | Ball scoring by zone, attack clips against a list, possession by team and by player, tracking and linking against a list of who is who | Event metrics |
| `render/` | Drawing on frames | |
| `storage/` | Game workspaces, the game registry and the rule of the split | Storage interface and OneDrive adapter (M1) |
| `pipeline/` | Stages, runner, applying corrections, preparing the doubts to review, benchmark, speed test, adding games, splitting them and refusing those a command may not use, cutting clips for labelling and choosing their moments, preparing clips and their videos for the label tool, overlay, attack clips and their score, possession score, player score, drafting clips, exporting labels, building the training set and training on it, cleaning old runs | |
| `cli/` | The `scout` command | |

## Stack

| Part | Choice | Why |
|---|---|---|
| Language and packages | Python 3.12, uv | [ADR-002](decisions/002-python-uv.md) |
| Pipeline | Own runner, saved stages | [ADR-003](decisions/003-staged-pipeline.md) |
| Tables | Parquet, polars, DuckDB if wanted | [ADR-004](decisions/004-parquet-tables.md) |
| Detection | RF-DETR Small | [ADR-006](decisions/006-rf-detr.md) |
| Ball candidates | Detector and motion | [ADR-007](decisions/007-ball-candidates.md) |
| Ball tracking | Offline search for the best path, in the `ball` stage | [ADR-007b](decisions/007b-offline-ball-tracking.md) |
| Player tracking | ByteTrack from `trackers` | [ADR-008](decisions/008-bytetrack.md) |
| Footage | Local files now, OneDrive through rclone next | [ADR-009](decisions/009-storage.md) |
| Compute | Mac, Colab, serverless L4 | [ADR-010](decisions/010-compute.md) |
| Labels | Own browser tool | [ADR-011](decisions/011-labels.md) |
| Drafting | Opus 5.6 at low effort | [ADR-015](decisions/015-opus-drafts.md) |

## All decisions

| ADR | Title | Status |
|---|---|---|
| [001](decisions/001-new-repo-frozen-lab.md) | New repo; the lab stays frozen | Accepted |
| [002](decisions/002-python-uv.md) | Python 3.12, uv and a lockfile | Accepted |
| [003](decisions/003-staged-pipeline.md) | Stages with saved, versioned artifacts | Accepted |
| [004](decisions/004-parquet-tables.md) | Parquet tables, JSON manifests | Accepted |
| [005](decisions/005-provenance.md) | Every record says how sure we are | Accepted |
| [006](decisions/006-rf-detr.md) | RF-DETR for players and first for the ball | Accepted |
| [007](decisions/007-ball-candidates.md) | A list of ball candidates | Accepted |
| [007b](decisions/007b-offline-ball-tracking.md) | Offline ball tracking | Accepted |
| [008](decisions/008-bytetrack.md) | ByteTrack for players | Accepted |
| [009](decisions/009-storage.md) | Storage interface, OneDrive | Accepted, not built |
| [010](decisions/010-compute.md) | Mac, Colab, serverless L4 | Accepted |
| [011](decisions/011-labels.md) | Label tool, draft format, bursts | Accepted, partly built |
| [012](decisions/012-evaluation.md) | Held-out games and field zones | Accepted |
| [013](decisions/013-first-deliverable.md) | Ball and possession first; attack clips as the first feature | Accepted |
| [014](decisions/014-pixel-coordinates.md) | Pixels for now | Accepted |
| [015](decisions/015-opus-drafts.md) | Opus drafts clips | Accepted |
| [016](decisions/016-tracklet-linking.md) | Linking tracklets offline | Accepted |
| [017](decisions/017-flexus.md) | Flexus does the coding tasks | Accepted |
| [018](decisions/018-ball-box.md) | One fixed square box around each ball label | Accepted |
| [019](decisions/019-ball-tracker-next.md) | Improve the ball tracker before the attack clips' rule | Accepted |
| [020](decisions/020-applying-corrections.md) | Corrections point at a time and place, and are an input of the stages | Accepted |
| [021](decisions/021-review-order.md) | Review first the doubts that could change the most events | Accepted |
| [022](decisions/022-cut-by-colour.md) | A stage of its own cuts a tracklet where the shirt changes colour | Accepted |
| [023](decisions/023-game-split.md) | The split follows a hash of the date, and a saved place never changes | Accepted |
| [024](decisions/024-moments-to-label.md) | The moments to label are evenly spaced, whatever they show | Accepted |
| [025](decisions/025-answers-to-doubts.md) | Every doubt takes yes, no or "I don't know" | Accepted |
| [026](decisions/026-first-training-set.md) | The first training uses 50 bursts | Accepted |
| [027](decisions/027-first-ball-training.md) | The ball detector trains on crops from train games, with one command | Accepted |
| [028](decisions/028-wasb-weights.md) | WASB's published weights are for measuring only | Accepted |
| [029](decisions/029-wasb-training.md) | WASB trains from nothing, in our own loop, on the clips that RF-DETR trains on | Accepted |
| [030](decisions/030-ball-goal.md) | The ball goal for M3, and three trainings whatever the first one gives | Accepted |
| [031](decisions/031-telling-players-apart.md) | Clothes, height and skin colour may settle a doubt between players | Accepted |

## Where later features plug in

| Feature | What gets added | Needs first |
|---|---|---|
| Distance, speed, heatmaps | A `calibration` stage, then a stage that reads its table | Lens correction and homography |
| Player statistics and profiles | A stage after `events` and linking | Linking, and a line-up per game |
| Other highlights | A stage that picks time ranges | Reviewed events |
| Identity across games, balanced teams | A layer above games. Workspaces stay as they are | Player statistics |
| The app | A reader of the tables, and a writer of corrections | Gate D2 |
