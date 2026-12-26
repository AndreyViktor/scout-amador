# Data model

The schemas in code are in [`core/schemas.py`](../src/scout_amador/core/schemas.py). Change both together.

## Conventions

- **Coordinates** are pixels of the source video. The origin is the top left, and y grows downwards.
- **Frames** count from 0. `time_s` is frame ÷ fps, in seconds. Sources must have a constant frame rate, so the two always agree. In a game in several files, both count from the start of the game, not of each file.
- **Boxes** are `x1, y1` (top left) and `x2, y2` (bottom right).
- **Scores** go from 0 to 1. They rank candidates of one source and are not probabilities.
- **Null** means there is no value. It is never written as 0 or an empty string.

## States

| `state` | Meaning |
|---|---|
| `detected` | A model saw it directly in that frame |
| `inferred` | Derived: interpolated, voted or produced by a rule. Hand-placed positions in a model's draft count as inferred too |
| `reviewed` | A person confirmed or corrected it |
| `unavailable` | We don't know |

## Workspace

```
data/games/<id>/
  game.json            what the source is: files in playing order, each with its frames and fingerprint; fps and size.
                       cut_from, for a clip from scout clip: the game, and start_s, the time in it of the first frame.
                       It is null for anything else, and missing in files from before it existed
  config.yaml          settings for this game, on top of configs/default.yaml
  goals.yaml           goal regions, written by scout mark-goals; they win over config.yaml
  source.mp4           the video, if it was copied in; several files are source-1.mp4, source-2.mp4 and so on
  runs/<stage>/<key>/  the stage's tables and manifest.json
  runs/latest.json     which run folder of each stage is current
  runs/latest-attacks.json   the same, for scout attacks
  attacks/             one clip per attack, attacks.csv, and made.json (the tool's own log)
  clip-draft.csv       suggested clip labels: file, start_s, end_s, label, sure (yes or no), note
  clip-labels.csv      what a person said each clip shows, written by scout review-clips: see Labels
  overlay.mp4          annotated video, if asked for
  corrections.jsonl    append-only log of what people changed
  frames/<n>.jpg       every frame of a labelled clip
  labels/              ball.parquet, meta.json, drafts/<name>.parquet; from scout draft also <name>.csv and <name>.json,
                       what Claude wrote and replied, kept even if the draft was refused.
                       A good place for possession.csv and players.csv, which a person writes: see Labels
  benchmark/           results.json, candidates_<model>.parquet; speed.csv, from the last scout speed
  export/coco/         copies of the reviewed frames, <id>-<n>.jpg, and _annotations.coco.json, from scout export;
                       replaced whole each time
  export/wasb/<id>/<first frame>/   the same frames for WASB, from scout export --format wasb: one folder for each stretch
                       without gaps, with 000000.jpg, 000001.jpg and so on, and Label.csv; also replaced whole
  reference/           other people's or models' tables, kept to read only
```

A game and a clip have the same layout. `data/` is never committed. Here it is a link to `../scout-amador-data`, which is itself a link to a folder on an external drive, so the drive must be connected. It is outside the repo so that Flexus's sessions can't change it ([ADR-017](decisions/017-flexus.md)). `SCOUT_DATA` points to another folder.

### The game registry

```
data/incoming/<date>/  full recordings as the camera made them, one folder per game, YYYY-MM-DD. Never changed
data/registry.json     every game and its place in the split, written by scout games split
```

`registry.json` holds a list, `games`, in order of date. Which games are holdout or tune is never written in the repo.

| Field | Meaning |
|---|---|
| `id` | The game's date, as its folder is called |
| `place` | `train`, `tune` or `holdout`: [the split](evaluation.md#splits) |
| `files` | In playing order, each with its `path` inside `data/` and its `fingerprint`, the same one as in `game.json`. Files that are gone stay in the list. So does a file replaced by another with the same name, right after the new one: two entries can share a `path` |

### Training

```
data/training/ball/    written by scout training-set, replaced whole each time. It holds footage
  train/, valid/       crops, <clip>-<frame>-<number>.jpg, and _annotations.coco.json
  set.json             settings; sides: for train and valid, the games, clips, images and balls (crops with a ball)
data/training/ball-wasb/   the same for WASB, from scout training-set --format wasb
  train/, valid/       <clip>/<first frame>-<window>/, with 000000.jpg to 000002.jpg and Label.csv, as in export/wasb/
  set.json             the same, with format: wasb. It counts samples (of 3 images) and balls (images with a ball)
models/<name>/         one training, brought back from Colab by hand. Never committed
  weights.pth          the best weights
  metrics.csv          figures for each epoch: rfdetr's, or for WASB the learning rate and the loss on each side
  training.json        model; weights_sha256; settings; setup: device and versions; set: a copy of set.json
```

For RF-DETR, `scout train` also leaves rfdetr's own files in `rfdetr/`, inside its output folder. They aren't needed.

## Tables from the pipeline

**`frames`** (detect, in parts): `frame`, `time_s`. One row per analysed frame.

**`persons`** (detect, in parts): one row per person box, before tracking.

| Column | Type | Meaning |
|---|---|---|
| `frame`, `time_s` | int, float | |
| `det_id` | int | Unique in the game: frame × 1000 + position in the frame |
| `x1, y1, x2, y2` | float | Box |
| `score` | float | Detector score |
| `torso` | binary | Colour histogram of the chest: pairs of uint16 (bin, pixel count). Empty if the player is too small |

**`ball_candidates`** (detect, in parts): `frame`, `time_s`, `x`, `y`, `size`, `score`, `source`. `x, y` is the centre. `size` is the longer side of the box, and null for motion. `source` is `detector` or `motion`. For motion, the score is the mean brightness change of the blob.

**`tracklets`** (players, and again in cuts): one row per tracked player per frame. `frame`, `time_s`, `tracklet_id`, `det_id`, box, `foot_x`, `foot_y` (bottom centre of the box), `score`, `state`. One person can have several tracklets. The table of `cuts` has the same rows, but the later parts of a cut tracklet have new numbers. Every later table uses the numbers of `cuts`.

**`cuts`** (cuts): one row per cut of a tracklet where the shirt changes colour. It has no `state`, because a cut is always a guess.

| Column | Type | Meaning |
|---|---|---|
| `time_s` | float | Time of the first box of the new part |
| `from_tracklet`, `to_tracklet` | int | The part just before the cut, and the new part. The first part keeps the tracklet's number. The others get numbers that no tracklet had |

**`tracklet_teams`** (teams)

| Column | Type | Meaning |
|---|---|---|
| `tracklet_id` | int | |
| `team` | string | A name from `teams.names`, or `uncertain` |
| `votes`, `frames` | int | Frames that voted for that team, and all frames of the tracklet. `votes` is null when a person gave the team |
| `basis` | string | `colour`, `keeper_zone`, `none`, or `person` when a person gave the answer |
| `state` | string | `inferred`, `reviewed` when a person gave the team, or `unavailable` when uncertain, even if a person said that it can't be told |

**`tracklet_players`** (linking): one row for every tracklet.

| Column | Type | Meaning |
|---|---|---|
| `tracklet_id` | int | |
| `player_id` | int | The player's number: the `tracklet_id` of their first tracklet |
| `state` | string | `inferred` if the tracklet was joined to another. `unavailable` if it was joined to none: we don't know whether another tracklet is the same person, so don't read it as a whole player |

**`link_doubts`** (linking): one row for every pair of tracklets that may be one player and wasn't joined.

| Column | Type | Meaning |
|---|---|---|
| `start_s`, `end_s` | float | When the first tracklet ends, and when the second starts |
| `from_tracklet`, `to_tracklet` | int | The first and the second |
| `reason` | string | `tie` (another partner fits about as well), `no_colour` (one has no torso colour), `teams` (part of a chain that would mix two teams) or `cut` (part of a chain that would bring the two parts of a cut together). The two parts themselves are never a doubt |

**`ball`** (ball): one row per frame. `frame`, `time_s`, `x`, `y`, `size`, `score`, `source`, `state`. The state is `detected`, `inferred` or `unavailable`. An `inferred` row has `x` and `y`, but no `size` or `score`. It is a short gap that was filled, with no `source`, or a position that comes from a motion blob, with `source` `motion`. An `unavailable` row has none of them.

**`possession_frames`** (possession): one row per frame. `frame`, `time_s`, `tracklet_id` (null if nobody has the ball), `ball_visible` (true only where the ball was `detected`).

**`possessions`** (possession): one row per stretch of a player. `start_s`, `end_s`, `player_id` (as in `tracklet_players`), `team` (the known team of any of the player's tracklets, or `uncertain`), `frames` (those with the ball, in all of the player's tracklets), `state`.

**`events`** (events)

| Column | Type | Meaning |
|---|---|---|
| `time_s` | float | When the first player last had the ball |
| `type` | string | `pass_candidate`, `turnover_candidate`, or `possession_change` when a team is uncertain. A reviewed event is a `pass`, a `turnover` or a `possession_change` |
| `from_player`, `from_team`, `to_player`, `to_team` | int, string | Two different player numbers, as in `tracklet_players`, and their teams. In a reviewed event the teams are what the person said. A player is null if nobody is tracked there in this run, and both have the same number if linking joined them |
| `gap_s` | float | Time between the two possessions |
| `ball_visible_in_gap` | float | Share of frames in the gap where the ball was seen |
| `confidence` | string | `medium` or `low`. Rules alone never give `high`: only a reviewed event has it |
| `flags` | string | Any of `team_unknown`, `long_gap`, `ball_not_visible`, joined by `;`. Empty in a reviewed event |
| `state` | string | `inferred`, or `reviewed` when a person accepted or corrected it |

**`review_queue`** (review): `time_s`, `end_s`, `kind` (`event`, `short_track`, `id_switch`, `ball_gap`), `reason`, `tracklets`, `why`. The order of the rows is the order to review them in: first the doubts whose answer could change the most known events ([ADR-021](decisions/021-review-order.md)). `reason` says what is in doubt, and `why` says why the row is where it is, and how long it lasts. In `tracklets`, an `event` has player numbers with a `P`, as in the overlay, such as `P3->P7`. The other kinds have tracklet numbers. Every `id_switch` is a row of `link_doubts`, with the same times.

**`attacks`** (attacks): one row per visit of the ball to a goal region. `start_s`, `end_s` (first and last sighting), `goal` (`left` or `right`), `sightings`, `best_score`, `clip`, `state`.

**`attack_clips`** (attacks): one row per clip. `clip`, `start_s`, `end_s`, `goals` (`left`, `right`, or both joined by `-`), `attacks` (visits in it).

**`summary.json`** (report): headline numbers of the run.

## Labels

**`labels/ball.parquet`** and **`labels/drafts/*.parquet`** (`ball_labels`): one row per frame.

| Column | Type | Meaning |
|---|---|---|
| `frame`, `time_s`, `x`, `y` | | Position of the ball's centre |
| `visibility` | string | `visible`, `hidden` (in play but can't be seen), `out` (out of frame), `unknown` (not judged) |
| `status` | string | `draft`, `confirmed` or `corrected` |
| `source` | string | Where the position came from, such as `manual` or `astra63:interpolated` |
| `state` | string | As above, derived from the other columns |

**`labels/meta.json`**: frames, fps, size, `hit_px` (the distance that counts as a hit) and `zones` (named time ranges scored apart).

**`clip-labels.csv`**: one row per labelled attack clip. A person chose every label in it, so each row counts as `reviewed`.

| Column | Meaning |
|---|---|
| `file` | The clip's name when a label was last saved. It holds the clip's number, which can change |
| `start_s`, `end_s` | The clip's times. These identify it |
| `label` | `goal`, `shot`, `defense`, `out`, `nothing` or `unsure` |
| `draft` | The label that was suggested, if any |

**`corrections.jsonl`**: one line per change, with `at` (UTC), `kind`, what was changed, `before` and `after`. A `ball_label` line names the `frame`. A `clip_label` line names the clip's `file`, `start_s` and `end_s`, and `before` is null for its first label. Lines of these two kinds change no table of the pipeline. The next two kinds do, in every `scout run` ([ADR-020](decisions/020-applying-corrections.md)). `scout review` writes them. The last kind, `doubt`, holds answers from the same page that no stage applies yet ([ADR-025](decisions/025-answers-to-doubts.md)).

An `event` line is an answer about one event, and a `team` line gives a person's team. Here they are on several lines to be readable, but in the file each is on one:

```
{"at": "2026-12-24T10:00:00+00:00", "kind": "event",
 "before": {"type": "possession_change",
            "from": {"time_s": 0.9, "x": 100.0, "y": 140.0, "team": "uncertain"},
            "to": {"time_s": 1.5, "x": 50.0, "y": 140.0, "team": "uncertain"}},
 "after": {"type": "turnover",
           "from": {"time_s": 0.9, "x": 100.0, "y": 140.0, "team": "red"},
           "to": {"time_s": 1.5, "x": 50.0, "y": 140.0, "team": "blue"}}}
{"at": "2026-12-24T10:01:00+00:00", "kind": "team",
 "time_s": 0.9, "x": 100.0, "y": 140.0, "before": "uncertain", "after": "red"}
```

| Field | Meaning |
|---|---|
| `time_s`, `x`, `y` | A place: it points at a person by the centre of their box at an analysed frame, in source pixels. Never a tracklet or player number, because those change from run to run. It means the person whose box holds the point at the frame nearest to that time. If several do, the one whose centre is nearest |
| `from`, `to` | The two people of an event: when the first last had the ball, and when the second first had it. `to` must be later |
| `team` | A name from `teams.names`, or `uncertain` |
| `type` | In `after`: `pass`, `turnover` or `possession_change`. `before` can also have the types of candidates. Two known teams must agree with it: the same for a pass, different for a turnover |
| `before` | The event or team as the table had it when the person answered. Required |
| `after` | What the person said. For an event, null means that it is no event, and `"unknown"` that the person doesn't know: it stays a candidate, and an earlier answer no longer counts. For a team, `uncertain` means that it can't be told |

A `doubt` line is an answer about tracks or about a stretch without the ball:

```
{"at": "2026-12-25T10:00:00+00:00", "kind": "doubt", "doubt": "id_switch", "time_s": 0.9, "end_s": 1.5,
 "people": [{"time_s": 0.9, "x": 100.0, "y": 140.0}, {"time_s": 1.5, "x": 50.0, "y": 140.0}],
 "before": null, "after": "yes"}
```

| Field | Meaning |
|---|---|
| `doubt` | `id_switch`, `short_track` or `ball_gap`, as in `review_queue` |
| `time_s`, `end_s` | The times of the doubt in the queue |
| `people` | Their places. For an `id_switch`, the last box of the first track and the first box of the second. For a `short_track`, its first box. For a `ball_gap`, none |
| `before` | The earlier answer, or null |
| `after` | `yes`, `no` or `unknown`. Yes means: they are the same person, it is one of the players, or there is play while the ball isn't seen |

The page takes a line as the answer to a doubt of the same kind with the same times and places. If tracking changes them, the doubt is a new one.

For all three kinds:

- **Order:** the last answer about an event, a tracklet or a doubt wins. Two events are the same if both of their times match, within 5 ms.
- **Refused:** an `event` or `team` line with a mistake or an extra field stops the run, and the error gives its `at`. `scout review` refuses such a line too, and a bad `doubt` line, before the page opens. A line that isn't a JSON object is refused by its number, whatever its kind.
- **Renaming a team** in the game's settings makes earlier lines with the old name refused.

**A list of goals and shots**, for `scout score-attacks`: a CSV that a person writes, in any folder. The game's own folder is a good place.

```
time,type,note
5:07,goal,header from a corner
1:02:40,shot,
```

| Column | Meaning |
|---|---|
| `time` | Time in the video, as `m:ss` or `h:mm:ss`. Without hours, minutes may go above 59. It may be approximate, but not after the end of the video |
| `type` | `goal`, or `shot` for a shot that wasn't a goal. Capitals and spaces around it don't matter |

Other columns are ignored, and so are blank lines, but not an empty row of commas (`,,`). Each goal or shot stays on one line: a quote has to close on the line where it opens, so a note can't have a line break. The first bad line is refused by its number, and then nothing is scored.

**Possession labels**, for `scout score-possession`: a CSV that a person writes, in any folder. `labels/possession.csv` in the clip's folder is a good place.

```
start_s,end_s,team,player
1.0,3.0,red,ana
3.0,4.0,red,bia
5.0,10.0,blue,
11.0,12.0,unsure,
```

| Column | Meaning |
|---|---|
| `start_s`, `end_s` | When the player has the ball, in seconds of the video, with a point for decimals. The end isn't included, so a row can start where the one above ends. It can't start before that, or end after the video |
| `team` | A name from `teams.names` in the last run, or `unsure` when it can't be judged who has the ball |
| `player` | The player's name, always written the same way. Empty if it isn't known. Never a tracklet number: those change from run to run |

**Label the whole clip.** Time without a row means that nobody has the ball.

**A list of players**, for `--players` of the same command: a CSV that says who each tracklet is. `labels/players.csv` is a good place.

```
tracklet,player
1,ana
2,bia
4,ana
```

| Column | Meaning |
|---|---|
| `tracklet` | The number, without `#`, once each. Every player number in `possessions` must be here: it is the player's first tracklet, the number after `P` in the overlay. The others may be |
| `player` | The name, as in the labels. A player can have several tracklets. For someone who isn't in the labels, such as a referee, use any other name |

**The list is for one run.** When players are tracked again, the numbers can mean other people. The command only notices if a number is missing or doesn't exist, so write the list again.

**Who is who, with the times:** `labels/players.json`, from the page used in [T213](evidence/T213.md). `names` has, for each tracklet, a list of `[first frame, name]`: the person from that frame on. A tracklet that changes person has several. `?` means the user didn't know, and an empty name that nobody answered. The first frames of a tracklet must go up. Capitals and spaces around a name don't matter, and other keys are ignored.

`scout score-players` reads it. The list was made on one saved run and doesn't say which, so the command looks in `runs/players/` for the run whose tracklets start, and change person, on the list's frames. **It can score any other run of the same clip too,** because it compares boxes, not numbers. The numbers are those of the `players` stage, before any cut. It needs that saved run, so keep it: [cleaning](stage-contracts.md#cleaning) can remove it.

In the two CSV files, capitals in teams and players don't matter, nor do spaces around a value. Extra columns, blank lines, quotes and bad lines work as in the list of goals and shots.

## Speed test

**`benchmark/speed.csv`** (`speed`), from `scout speed`: one row per measurement. Each run replaces it. Cells are empty where they don't apply. [What is measured](stage-contracts.md#speed-test).

| Column | Type | Meaning |
|---|---|---|
| `device` | string | The device and its hardware, such as `cuda (Tesla L4)` or `mps (arm64)` |
| `measure` | string | `decode` (reading the video alone), `engine` (the detect stage's own loop) or `detector` |
| `runtime` | string | `pytorch` or `tensorrt` |
| `precision` | string | `full` or `half` |
| `batch` | int | Images given to the detector at once |
| `frames` | int | Frames done in the time measured |
| `ms_per_frame` | float | Total time over `frames`. Empty if this machine can't do it: `note` says why |
| `wait_ms` | float | `engine` only: the part of `ms_per_frame` spent outside the detector |
| `setup_s` | float | Loading or building, and the first call. Not part of `ms_per_frame` |
| `note` | string | Why there is no time |

## Manifest

Every run folder has a `manifest.json`: `run_id`, `key`, `stage`, `stage_version`, `engine_version`, `game`, `source` (files and fingerprints), `settings`, `inputs` (run ids of the stages before it), `started_at`, `seconds`, `notes` and `outputs` (files and sizes). For `detect`, `notes` holds the model, the SHA-256 of its weights, the library versions and the device.
