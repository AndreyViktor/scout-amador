# Stage contracts

What each stage reads, writes and does. Columns are in [data-model.md](data-model.md), and default settings are in [`configs/default.yaml`](../configs/default.yaml). Stages are declared in [`pipeline/dag.py`](../src/scout_amador/pipeline/dag.py).

## detect

- **Reads:** the source video. Several files are read as one timeline, in the order they were added. **Settings:** `detect`, except the device.
- **Writes, in parts:** `persons`, `ball_candidates`, `frames`.
- **Does:** runs the detector on every frame, saves the torso histogram of each person, and finds small moving blobs. A pixel counts as moving when it differs from both an earlier and a later frame. With `every` above 1, it analyses only the frames that number divides. With `crop_top`, the detector doesn't see the top of the frame. Motion always sees all of it.
- **With tiles,** such as `detect.model: rfdetr-small@1280+5tiles`, the detector looks at 2 to 9 tiles side by side instead of the whole width at once. They have the full height that `crop_top` leaves, and neighbours share a tenth of the image's width. The long side is then each tile's, so the picture is enlarged more. What two tiles saw of the same thing is kept once: a whole box wins over one cut by a tile's edge, and then the higher score wins. The default has no tiles, and T304 decides.
- **Resumes** at the first chunk with a missing part.
- **Limits:** the stock model finds few balls. Motion also finds feet, shadows and reflections. With tiles, a frame takes several times longer and has several times more ball candidates. A person wider than the overlap can stay as two cut boxes, and a faint cut box can give way to a whole one too weak to be saved: [check](evidence/T302.md). The first and last frames of a video have no motion candidates. Time that wasn't recorded between two files isn't represented. A file with fewer frames than when it was added stops the stage with an error.

## players

- **Reads:** `frames`, `persons`. **Settings:** `players`, `pitch`.
- **Writes:** `tracklets`.
- **Does:** drops weak boxes and people whose feet are off the pitch, then links boxes with ByteTrack.
- **Limits:** no appearance, so tracks break in duels, and one person gets several. A referee or a person standing inside the pitch polygon is tracked like a player. When two people cross, a tracklet can go on with the other one.

## cuts

- **Reads:** `tracklets` of `players`, `persons`. **Settings:** `cuts`, and of `teams` only `names`, `colors`, `min_share` and `min_ratio`.
- **Writes:** `tracklets`, `cuts`.
- **Does:** cuts a tracklet where the shirt changes colour for good, because it is probably someone else from there on ([ADR-022](decisions/022-cut-by-colour.md)). Each frame votes for a vest colour, as in `teams`. The cut goes where the share of votes for some team differs most before and after, if it differs by `min_change` and each side has `min_colour_s` of votes. Then it looks again inside each part. No box is changed or lost: the later parts only get new numbers.
- **Every later stage reads these `tracklets`,** not those of `players`. So do the overlay and `scout score-players`.
- **Limits:** a change between two players of one team isn't seen, nor is a colour that comes back after equal times. A change of light can look like a change of shirt, mostly with a `black` team. A wrong cut stays, because linking never joins the two parts again.

## teams

- **Reads:** `tracklets`, `persons`, `frames`, and the `team` lines of [`corrections.jsonl`](data-model.md#labels). **Settings:** `teams`.
- **Writes:** `tracklet_teams`.
- **Does:** each frame votes for the vest colour that clearly leads in the torso, and a tracklet takes the team with enough votes. If colour doesn't settle it and the player stays in a `keeper_zones` polygon, they get that zone's team. Otherwise they are `uncertain`. Last, what a person said replaces the team of the tracklet at that time and place, so linking, possession and events use it.
- **Set per game:** `teams.names`, and `keeper_zones` if the keepers wear no bib.
- **Limits:** fixed colour ranges. `black` also matches dark kit under other bibs, and shade. A game with a team in dark shirts needs a look at the result. A person's answer reaches one tracklet, and the others only if linking joins them to it. If nobody is tracked at that place in this run, the answer isn't applied. The run says so, and the manifest's `notes` has the count.

## linking

- **Reads:** `tracklets`, `cuts`, `persons`, `tracklet_teams`. **Settings:** `linking`.
- **Writes:** `tracklet_players`, `link_doubts`.
- **Does:** finds the tracklets that are the same player, over the whole recording ([ADR-016](decisions/016-tracklet-linking.md)). Two are joined when the second starts soon after the first ends and near it, their teams don't clash, their torso colours are similar, and no other partner fits about as well. A player's number is that of their first tracklet. The two parts of a cut are never one player, not even through a third tracklet between them ([ADR-022](decisions/022-cut-by-colour.md)). When it isn't sure, it joins nothing and saves the pair as a doubt.
- **Limits:** a tracklet joined to none is `unavailable`: it may still be a piece of another player. A player who comes back after more than `max_gap_s` gets a new number. A pair that the rule refuses outright leaves no doubt. A tracklet that still holds two people after `cuts` stays that way. A part of a cut can be joined to someone else who was near: [why](evidence/T217.md#why-a-cut-makes-other-wrong-joins).

## ball

- **Reads:** `frames`, `ball_candidates`. **Settings:** `ball`, `ball_path`, `pitch`.
- **Writes:** `ball`.
- **Does:** keeps candidates from the chosen sources that are on or near the pitch. Drops spots that fire in too many frames, then caps the list per frame. Scores of two sources can't be compared, so each source is filtered apart, and the minimum score is for the detector only. Then it searches for the best path through what is left, over the whole recording ([ADR-007b](decisions/007b-offline-ball-tracking.md)). A candidate counts for more when others before and after lead to it. A short gap between two linked sightings is filled in a straight line and marked `inferred`. A longer one stays `unavailable`. A motion blob earns the fixed `ball_path.motion_worth`, whatever its score, and a position that comes from one is `inferred` too.
- **Limits:** it can only choose among the candidates, so a steady wrong one, such as a head, can still win. A ball seen once, with a low score, isn't reported. By default only the detector's candidates are used: with motion the search finds a little more and is wrong much more often ([clip01](evidence/T205.md), [the tune clips](evidence/T206.md)). In a short clip, a ball that lies still for more than `static_max_share` of the time is dropped as a fixture.

## possession

- **Reads:** `tracklets`, `tracklet_teams`, `tracklet_players`, `ball`. **Settings:** `possession`.
- **Writes:** `possession_frames`, `possessions`.
- **Does:** the player whose feet are nearest to the ball has it, if they are within `max_distance` player heights. Only a `detected` ball counts: a filled position gives nobody the ball. Tracklets that linking joined count as one player. Short losses don't end a possession, and very short possessions are dropped. The team is the known one of any of the player's tracklets.
- **Limits:** a wrong join gives one person's possession to another. A ball flying past a player counts as near them. No ball means no possession.

## events

- **Reads:** `possessions`, `possession_frames`, `tracklets`, `tracklet_players`, and the `event` lines of [`corrections.jsonl`](data-model.md#labels). **Settings:** `events`, and `teams.names` to check those lines.
- **Writes:** `events`.
- **Does:** turns each pair of consecutive possessions of two players into a candidate. Two in a row by the same player make none, however long the gap. Same team is a pass, different teams a turnover, and an uncertain team a change of possession. Long or unseen gaps lower the confidence.
- **Then applies what a person said** ([ADR-020](decisions/020-applying-corrections.md)). An accepted or corrected event is `reviewed`, replaces every candidate that overlaps it in time, and stays even if the rules no longer find it. A rejected one removes the candidates at that time between the same two people. "I don't know" takes back an earlier answer and leaves the candidate as it is.
- **Limits:** no shots, goals or restarts. A broken track that linking didn't join can still look like a pass from a player to themselves. A wrong join hides a real pass, and nothing warns about it. A pass and its return give no event if the other player's touch wasn't seen. A reviewed event also hides a new candidate that lasts much longer than it. If the people of a rejected event aren't tracked at that place in a new run, its candidate can come back. The run says how many answers have a person it can't find.

## review

- **Reads:** `events`, `tracklets`, `tracklet_players`, `link_doubts`, `ball`. **Settings:** `review`.
- **Writes:** `review_queue`.
- **Does:** lists low-confidence events, very short tracks, pairs of tracks that linking wasn't sure about, and long stretches without a ball.
- **Order:** most known events that the answer could change first ([ADR-021](decisions/021-review-order.md)). Ties go by kind (`event`, `ball_gap`, `id_switch`, `short_track`), then the longer one, then the earlier one. `why` says it in words.
- **Limits:** the count is of events already found, so a long stretch without the ball comes after every doubtful event, though a chance may hide in it. It doesn't know where the goals are. Several rows can wait for one answer, such as a player's team: the next run ranks the rest again. For an `id_switch` it counts the events that would move to another player, not a team that joining them would settle. A `short_track` that linking joined to others counts 0 even if it made an event: `why` says how many events of its player may depend on it. Answers to an `id_switch`, a `short_track` or a `ball_gap` are kept, but no stage applies them yet, so those rows stay in the queue.

## report

- **Reads:** the tables of all later stages. **Writes:** `summary.json`.

## attacks

Runs with `scout attacks`, not with `scout run`.

- **Reads:** `ball`. **Settings:** `attacks`.
- **Writes:** `attacks`, `attack_clips`.
- **Does:** counts a sighting when the ball is in a goal region, strong enough, and not so big that it must be close to the camera. A filled position has no score, so it never counts. Sightings close in time are one visit, and visits with too few are dropped. Each visit gets a clip with some time before and after, and overlapping clips become one.
- **Set per video:** `attacks.goals`, with `scout mark-goals`. Only the goal mouths: [why](evidence/2026-12-attack-clips.md#one-full-half).
- **Limits:** a visit is not a shot. The ball being fetched, or a pass near one's own goal, counts too. Sides are the image's left and right, not teams. The camera must not move.

## Outside the pipeline

### Attack clips

`scout attacks <game>` runs `detect`, `ball` and `attacks`, looking at the ball `looks_per_second` times a second and without motion candidates. With fewer looks, a short visit to a goal earns less, so the price of starting a ball path (`ball_path.start_cost`) is divided by the number of frames from one look to the next. The other prices stay, and at the default settings that means no gap is filled here: [check](evidence/T204.md#what-the-divided-price-does). It has its own detection run, so it neither reuses nor replaces the one from `scout run`. Then it cuts the clips into `attacks/`. Only clips it made itself are ever replaced or removed. `attacks.csv` is rewritten every time, so keep notes elsewhere. A clip holds the frames from `start_s` up to, but not including, `end_s`, with their sound, also when it goes from one file of the game to the next. A file without sound is silent in it. If a file has fewer frames than when the game was added, the cut is an error and leaves no clip. In a file with a slightly uneven frame rate, a clip can have a few frames more or less, and one after its last picture has none.

`scout mark-goals <game>` opens a page, on this computer only, to click the corners of each goal mouth. `--at` picks the second to show.

`scout review-clips <game>` opens a page, on this computer only, that plays each clip and saves one label for it: `goal`, `shot`, `defense`, `out`, `nothing` or `unsure`. If `clip-draft.csv` exists, its labels are shown as suggestions; a suggestion counts only once a person accepts it. A label belongs to the clip's times. It stays when only the clip's number changes, and a clip cut with other times needs a new one. Every change is saved and logged at once.

`scout score-attacks <game> <list.csv>` says which goals and shots on [a list](data-model.md#labels) have a clip, which are only near one, and how much is left to watch: [definitions](evaluation.md#attack-clips). It reads `attacks.csv` and the list, detects nothing and writes nothing. **Setting:** `scoring.near_s`, which no stage reads.

### Reviewing the doubts

`scout review <game>` opens a page, on this computer only, with every row of the last run's `review_queue`, in its order ([ADR-025](decisions/025-answers-to-doubts.md)). For each doubt it plays the video from `before_s` before it to `after_s` after it, with [the overlay](#overlay). Only the people in doubt have a thick box and their number. A doubt longer than `part_s`, with the seconds around it, plays in equal parts that together show every frame. **Settings:** `review_page`, which no stage reads.

- **Answers:** yes, no or "I don't know", to one question for each kind. For an event the person can also give the team of both people, with any of the answers. The type of the event follows from the teams.
- **Saved at once** in [`corrections.jsonl`](data-model.md#labels). An answer can be changed, and is there when the page opens again. The next `scout run` applies those about events and teams. The others change no table yet.
- **A changed team** is shown in the other doubts about the same tracklet, and is said again for those that already have a yes. The player's other tracklets keep their known team, and what a yes kept, because linking may have joined two people. One whose team nothing says is shown with the player's team, or as uncertain if the player's known teams differ. An event that an earlier run made `reviewed` is no longer in the queue, so it keeps the teams it was given.
- **Clips** are made when the page asks, in a temporary folder that goes when the command stops. If the game is analysed again while the page is open, no more clips are made, because their numbers would be others. Answers are still saved.
- **Refused before the page opens:** a game without a run, a run from before the `cuts` stage or with other team names than the settings, a missing video, and a bad `event`, `team` or `doubt` line in the log. An empty queue is said, and is no error.
- **Limits:** no sound. It can't point at another person, move an event or add one that nobody found. Use one window at a time: an answer in a second one also saves the teams it still shows, which may be old.

### Possession score

`scout score-possession <game> <labels.csv> [--players <players.csv>]` says how much of the time the last `scout run` was right about who had the ball: [definitions](evaluation.md#possession). It reads `possessions`, `tracklet_teams`, the team names that run used, and [the two files](data-model.md#labels). It runs no stage and writes nothing. If settings changed since the last run, it still scores that run. A run from before possession went by player is refused: use `scout run` again. A file with a mistake is refused, and then nothing is scored. It scores the tables with any team corrections applied, which favours the engine, so don't correct teams in a game used to measure it.

### Player score

`scout score-players <game>` says how well the last `scout run` follows each person: [definitions](evaluation.md#tracking-and-linking). It reads `tracklets` and `tracklet_players` of that run, `labels/players.json`, and the `tracklets` of [the saved run the list was made on](data-model.md#labels), which it finds by itself. If that run has a `cuts` stage, it scores the cut tracklets and says which cuts were wrong. It prints tracklet numbers and times, never a name. It runs no stage and writes nothing. **Settings:** `scoring.same_box_iou` and `scoring.min_stretch_s`, which no stage reads. It refuses a list with a mistake, one that fits no saved run or several that differ, and a last run from before linking.

### Cleaning

`scout clean <game>` lists the game's old run folders: when each was made, how long its stage took, and its size. It removes nothing. `--remove` removes the folders it lists, without asking again.

- **Old:** a finished folder, with a manifest, that no record of current runs names. A record is any `runs/*.json`: `latest.json`, `latest-attacks.json`, and any other a pipeline left there.
- **Kept, and named in the output:** unfinished folders, without a manifest. The stage may be running, and `detect` can resume from its finished chunks.
- **Never touched:** current runs, links, and everything outside `runs/<stage>/<key>/`.
- **Refused:** a game without a record, or with a record or an old folder's manifest that can't be read. Then nothing is removed.

**Don't use `--remove` while the game is being analysed, or after a run that failed.** A record is written only when the whole run ends, so until then the new `detect` folder counts as old. Finish the run first.

**`--remove` also removes the run that a list of who is who was made on,** once the last run has another `players` folder, such as after a change of tracking settings. Changing only `cuts` or `teams` keeps it. `scout score-players` then can't use the list until that run is made again.

Going back to the settings of a removed folder means running its stage again. For `detect`, that needs the footage.

### Speed test

`scout speed <game>` times the detector on this machine and writes [one table](data-model.md#speed-test), `benchmark/speed.csv`. It needs only the video, changes no run, and saves no detections. The model, the device and the crop come from the game's `detect` settings. **Settings:** `speed`, which no stage reads.

| Row | What is timed |
|---|---|
| `decode` | Reading the video, and nothing else |
| `engine` | The detect stage's own loop, one frame at a time in full precision. `wait_ms` is what it spends outside the detector: reading, motion and colours |
| `detector`, `pytorch` | The same frames from memory, for each batch size, in full and in half precision |
| `detector`, `tensorrt` | The same in half precision, with the largest batch only, because each size needs its own build |

- **Time:** each row stops after the batch that crosses `speed.seconds`. Loading, building and the first call of each kind come on top, in `setup_s`.
- **What the machine can't do** is a row with a note instead of a time: half precision on the CPU, too little memory, or TensorRT without an NVIDIA GPU or its packages. Any other error stops the command, and the rows so far stay in the table.
- **`wait_ms` is the least the GPU waits.** The detector's own time includes preparing the image and reading the result, and part of that is also the CPU's work.
- **It says nothing about quality.** Whether detections stay as good in half precision or with TensorRT is not checked.

TensorRT's packages exist for Linux only and aren't in the lockfile. On the rented machine, install them by hand and stop uv from removing them. Not tried yet:

```bash
uv pip install "rfdetr[tensorrt]==1.13.2"     # the version in pyproject.toml
uv run --no-sync scout speed <game>
```

### Drafting

`scout draft <clip>...` lets Claude draft the ball labels of one or more clips, on the user's subscription ([ADR-015](decisions/015-opus-drafts.md)). Full games are refused. **Settings:** `draft`, which no stage reads. They come from the defaults and `--config`, not from a game's own `config.yaml`. `--name` changes the name the drafts are saved under.

- **What Claude sees:** a temporary folder with copies of the clip's frames, numbered as in the label tool, and a prompt with the format below. Nothing else is put there but an empty `tmp` folder. The run isn't locked into it: the prompt only asks it to stay there.
- **Temporary files:** they go in that `tmp`, which Claude gets as `TMPDIR` and `CLAUDE_CODE_TMPDIR`. The whole folder is removed after every run, good, refused or interrupted. If something still writes in it, scout tries again for a few seconds. If that doesn't help, the output names the folder, to be removed by hand, and the draft is saved as usual.
- **Account:** the user's `CLAUDE*` and `ANTHROPIC_*` variables aren't passed on, so an API key is never charged.
- **Skipped:** a clip that already has a draft with that name. So the same command again drafts only what is missing.
- **Refused:** a draft that breaks the format, or a run that ends without one. The other clips go on, and the command ends with an error. To use a refused draft, fix `labels/drafts/<name>.csv` and give it to `scout import-draft`. Running `scout draft` again replaces that file.
- **Stopped:** when a run doesn't finish, such as at a usage limit, nothing from it is imported and no other clip is started. The drafts made before it stay.
- **Interrupted:** Ctrl+C, `kill` and a closed terminal stop `claude` first, and then remove the folder. One that comes while the folder is being removed waits until that is done. No draft is saved, but if `claude` had finished, its CSV is in `labels/drafts/`, for `scout import-draft`. What can still leave it behind: [limits](evidence/T119.md#limits).

### Draft import

`scout import-draft <clip> file.csv --name <model>` accepts one format:

```
frame,time_s,x,y,visibility,source
0,0.0,1618,853,visible,detected
1,0.033,1617,853,visible,interpolated
2,0.067,,,hidden,
```

- Exactly these columns, and one row for every frame of the clip, in order.
- `time_s` matches frame ÷ fps, within half a frame.
- `visibility` is `visible`, `hidden` or `out`. A visible ball has a position; the others don't.
- `source` is `detected`, `interpolated` or `manual`, and empty without a position.
- Positions are inside the frame.

Anything else is rejected, with the reasons. Nothing is repaired silently.

### The split

`scout games split` finds the games in `data/incoming/<date>/`, gives each new one a place, and saves [the registry](data-model.md#the-game-registry). It reads the first and last MiB of each video, and changes nothing in `incoming/`. **Settings:** `split`, from `configs/default.yaml` only. No stage reads it. [Why it works this way](decisions/023-game-split.md).

- **Places:** by a hash of the date, first holdout, then tune, and the rest train. Games in `split.never_holdout` are passed over for holdout.
- **Running it again** adds new games and files. A place that was saved never changes, even if the game's files are gone, which the output says. If a video was replaced by another with the same name, the earlier one stays in the registry too, and the output names the game: what was made from it is still refused.
- **A video that is now in another game's folder** stops the split, also when two games' videos were swapped. The message lists every such video, the game it was in and its fingerprint. If it was in the wrong folder before, remove the entry with that fingerprint from that game's `files` in `registry.json`, and run the split again. If not, put the video back. The split doesn't choose, because a holdout video could become a train one unnoticed.
- **Playing order:** `GOPRnnnn`, then `GO01nnnn`, `GO02nnnn` and so on. A game with a single file may have any name.
- **Skipped,** and named in the output: folders that aren't a date, or have no `.mp4`. Loose files and hidden ones are ignored.
- **Refused, and nothing is written:** no games, too few to fill tune and holdout and leave one for train, several files in a game not named as a GoPro does, the same video twice, a video that is now in another game's folder, a saved holdout game that is now in `split.never_holdout`, and a registry that can't be read.

**Holdout games are refused** by `scout export`, `scout bench`, `scout score-attacks`, `scout score-possession` and `scout score-players`, before any work. A game or clip counts as holdout if one of its files is in a holdout game, if it was cut from one, also through another clip, or if its id is the date or starts with it and `-`. Everything else, such as cutting, labelling and `scout run`, still works on them. Without a registry nothing is refused.

**`scout export` also refuses tune games,** recognised the same way, because training labels come [only from train](evaluation.md#splits). The other four commands accept them. A clip whose game isn't in the split, such as clip01, can be exported. [`scout training-set`](#training) is stricter: it takes clips of train games only, and needs a registry.

### Cutting a clip for labelling

`scout clip <game> --at <second> --seconds <length>` cuts a part of a game and adds it to the data folder as a clip, ready for `scout label`. Both options are required. The time counts over all the files of the game.

- **First frame:** the first one at or after the time given. The clip's id is `<game>-<number of that frame>`, such as `friday-game-022500`. Its `game.json` keeps the game and the time of that frame. Frames count from the first picture, also in a file whose video starts after its sound: [check](evidence/T120.md).
- **The clip:** a constant 30 fps, at the speed of the game, without sound ([ADR-009](decisions/009-storage.md)). A game at another rate has frames repeated or left out. At 29.97 fps, no frame of a clip of up to 15 s is.
- **Refused, and nothing is added:** an unknown game, a time below 0, a length without a single frame, a clip that would end after the game, a source file with fewer frames than when it was added, and a clip that already exists. A second clip from the same frame counts as existing, even with another length.
- **Limits:** the game's vest colours and goals aren't copied. In a file with a slightly uneven frame rate, the first frame can differ from the number in the id, or the clip can be refused. A 29.97 fps clip longer than about 16 s repeats a frame now and then: [check](evidence/T108.md).

### The moments to label

`scout moments <game>` chooses the moments to label in a game and cuts each one as `scout clip` does. The game is one of [the registry](data-model.md#the-game-registry), added with `scout games add` under its date. **Settings:** `moments`, from `configs/default.yaml` only. No stage reads it. [Why it works this way](decisions/024-moments-to-label.md).

- **The rule:** the game is divided into as many equal parts as there are moments, and each moment is in the middle of its part. A train game gives short bursts, and a tune or holdout game gives fewer, longer clips. Only the length, the frame rate and the place count, never what the video shows.
- **Running it again** cuts only what is missing. A clip that is already there with the same start and length is kept, also if `scout clip` made it.
- **A game without some of its files** is cut from those it has, and the output names the others.
- **Refused, and nothing is cut:** no registry, a game that isn't in it under that id (a clip or one part of a game, for example), a file that isn't that game's, files out of playing order, a game too short for its moments, and another clip under the id of a moment.

### Label tool

`scout label <clip>...` opens the browser tool on this computer only. With several clips, the first page lists them in the order given, with how many frames of each are reviewed. An unknown clip is refused before anything opens.

- **Labels:** each clip starts from its saved labels, or from a draft if there are none. Every change is saved and logged at once. "Next unreviewed" goes to interpolated positions first. The frames of a clip in several files are numbered over the whole clip.
- **The video** shows the clip with a few seconds of its game before and after, and the label's mark on top. It joins the clip's own file to the seconds around it, so the mark stays on its frame. It is made when the page asks for it, in a temporary folder that goes when the command stops. **Settings:** `label_page.before_s` and `label_page.after_s`, from `configs/default.yaml` only. No stage reads them.
- **Without its game on the disk,** or if it wasn't cut from one, a clip plays alone. If the clip's own video is missing but its frames are there, the page opens without a video.
- **C confirms every frame not reviewed yet as the draft says:** visible where the draft put the ball, hidden or out where it says so. Where the draft says hidden or out and `Fill gaps` placed the ball, the draft wins. Any other filled position becomes visible. Reviewed frames stay as they were, and a frame with neither a position nor a word from the draft stays unreviewed. One Undo takes it all back.

### Export

`scout export <clip> [--format coco|wasb]` writes the clip's reviewed ball labels, with a copy of each frame, to `export/<format>/`. The default is `coco`. The two folders don't affect each other.

- **Exported:** frames reviewed as visible, with a position, and frames reviewed as hidden or out. The last two count as having no ball to find, even if the label kept a position.
- **Left out,** and counted in the output: frames not reviewed, with unknown visibility, or visible without a position.
- **Refused:** a clip without labels, or with no frame to export.
- **Exporting again** replaces that format's whole folder, so keep nothing of your own in it. If it is refused or interrupted, the earlier export stays. Labels are only read. Missing frames are extracted first, as the label tool does.

The folder holds footage, so [the privacy rules](risks-and-hypotheses.md#privacy) apply to every copy of it. Clips from a tune or holdout game are [refused](#the-split).

**COCO** is for box detectors. The images are `<clip>-<frame>.jpg`, next to `_annotations.coco.json`, with one class, `ball`. It is the layout RF-DETR reads as a `train/` or `valid/` folder. The box is a square of one size, centred on the label and scaled to the frame height. At the edge of the image it isn't cut, so it can have negative corners: [ADR-018](decisions/018-ball-box.md). **Setting:** `export.ball_box_px`, which no stage reads.

**WASB** gets the layout of its tennis reader, `<clip>/<first frame>/`:

- **One folder for each stretch** of consecutive exported frames, because the reader can't take gaps. Its name is the stretch's first frame, with 6 digits.
- **Images** are `000000.jpg`, `000001.jpg` and so on, from 0 in every stretch. Folder number + file number = frame of the clip.
- **`Label.csv`** has one row per image: `file name`, `visibility`, `x-coordinate`, `y-coordinate`. Visibility is 1 for a visible ball and 0 for hidden or out, which have no position. Positions are in pixels, as labelled.
- **Short stretches** are written too. WASB takes 3 frames at a time, so it gets nothing to train on from a stretch of 1 or 2.
- **In WASB's settings:** `root_dir` is `export/wasb`, a match is the clip's id, `ext` is `.jpg`, `csv_filename` is `Label.csv`, and `visible_flags` is `[1, 2]`.

### Training

How a ball model is trained, outside the pipeline: RF-DETR, or [WASB](#training-wasb). [Why it works this way](decisions/027-first-ball-training.md).

**`scout training-set`** writes `data/training/ball/`, with `train/` to learn from and `valid/` to check the training, each in the COCO layout above.

- **Taken:** every clip of a train game with reviewed ball labels. Which frames count and what the box is are the same as in [Export](#export). Clips of tune and holdout games, and those outside the split, are skipped.
- **Crops:** of one frame in `every`, `crops` squares of `crop_px` at 1080p, scaled to the frame height and not resized. The first holds the ball if it is visible, and the others are anywhere. A crop holds the ball with some room around its box, or none of it. At the image's edge the box isn't cut.
- **Sides:** `check_games` whole games go to `valid/`, by the hash of their id.
- **The same labels and settings** give the same files. `set.json` says the settings, and the games, clips and amounts of each side.
- **Refused, and the earlier set stays:** no registry, too few games to leave one in `train/`, a frame that can't be read or isn't the size of its labels.

**`scout train <set> <out>`** trains RF-DETR Small from the stock weights, and writes [`weights.pth`, `metrics.csv` and `training.json`](data-model.md#training) to a new folder. It needs the packages of `uv sync --group train`. What isn't in the settings is rfdetr's default. It is meant for Colab, through [`notebooks/train_rfdetr.ipynb`](../notebooks/train_rfdetr.ipynb), which has the steps. **Refused, and nothing is written:** a folder that `scout training-set` didn't write or that lacks images, an output folder that exists, and missing packages.

**Settings:** `training`, and `export.ball_box_px`, from `configs/default.yaml` or `--config`. A game's own `config.yaml` doesn't count. No stage reads them. The device is `detect.device`.

**Using the weights:** `rfdetr-small@1280:<folder>/weights.pth` as the model of `scout bench` or `detect.model`. The size must be the one they were trained as, and they must have a class `ball`. **They find no people,** so `scout run` with them has no players. Give each training its own folder: the cache of `detect` knows weights by their path, not by what is in the file.

### Training WASB

The same two commands train WASB on the same clips. **It starts from random weights,** not from the published ones. [Why it works this way](decisions/029-wasb-training.md).

**`scout training-set --format wasb`** writes `data/training/ball-wasb/`, and leaves RF-DETR's set alone. Clips, check games and what counts as reviewed are the same as above.

- **A sample** is 3 reviewed frames in a row, from each frame whose number divides by `every`. No sample crosses a gap. `crops` windows are cut from it, each at one place in the 3 frames.
- **A window** is `window_px` wide at 1080p, scaled to the frame height, and 16:9. The first holds the ball that is nearest to the middle frame, if any is visible. The others are anywhere.
- **Each image has its own position,** in pixels of the window, or none when the ball is hidden, out, or has its centre outside the window.
- **A clip without 3 such frames in a row** is left out and named. That changes no game's side.
- **Refused, and the earlier set stays:** what is refused above, and a side without any sample.

**`scout train <set> <out>`** sees from `set.json` that the set is for WASB, and writes the same three files. It needs no training packages. Each epoch prints its loss, and the weights with the lowest loss on `valid/` are kept. If that loss is never a number, there is an error and no weights. It is meant for Colab, through [`notebooks/train_wasb.ipynb`](../notebooks/train_wasb.ipynb). **Refused, and nothing is written:** a set that lacks an image, a table or a sample, and an output folder that exists.

**Settings:** `wasb_training`, and `every`, `crops`, `check_games`, `workers` and `seed` of `training`.

**Using the weights:** `wasb@<window_px>:<folder>/weights.pth` as a model of [`scout bench`](evaluation.md#wasb), the only command that runs WASB.

### Overlay

`scout run <game> --overlay` also draws the results on the video. Use `--start` and `--stop` for a part of it. Each box has the tracklet's number and then its player's, such as `#29 P10`. Two boxes with the same `P` were joined by `linking`. The line at the top names who has the ball by tracklet.
