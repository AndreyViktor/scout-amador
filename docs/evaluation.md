# Evaluation

How quality is measured. Results are in [evidence/](evidence/README.md).

## Splits

Whole games are split before any labelling: **5 tune, 5 holdout, and all the others train**. `scout games split` does it, [by a hash of the date](decisions/023-game-split.md), and saves it in `data/`, out of git.

- **Train:** training labels come only from these, and `scout export` [refuses tune and holdout games](stage-contracts.md#the-split). Every game gives a few one-second bursts. A tune or holdout game gives two 15 s clips instead. `scout moments` [chooses them](stage-contracts.md#the-moments-to-label) without looking at the video.
- **The training's own check** uses some of the train games, kept apart from the ones it learns from: [how](stage-contracts.md#training). It only picks the epoch. Its mAP, in `metrics.csv`, decides nothing else, because every box has [one made-up size](decisions/018-ball-box.md).
- **Tune:** choosing settings, thresholds and models. All experiments report on these.
- **Holdout:** scored once, at the end of a milestone. Never used to choose anything. The commands that tune or train [refuse these games](stage-contracts.md#the-split).
- The games that clip01, tabela, longer_video and go010934 come from are never in the holdout set, because the engine was built or tuned while looking at them. Nor is 2026-11-11, on which rules were compared.

## Zones

Report every ball result by zone, never only as an average. In a labelled clip, zones are named time ranges in `labels/meta.json`, such as "far sideline", "in the air", "goalmouth", "middle" and "near camera".

## Ball

| Term | Definition |
|---|---|
| **Hit** | A position within 20 px of the label at 1080p, scaled to the frame height. clip01 keeps the lab's 20 px unscaled, so its results stay comparable |
| **Recall** | Hits ÷ labelled frames where the ball is visible |
| **Precision** | Hits ÷ frames where a ball was reported. A ball reported in a frame labelled hidden or out counts as wrong |
| **Best threshold** | The score threshold with the highest F1. It is chosen on the same clip, so it flatters the model slightly |
| **Reachable** | Share of visible balls with any candidate on them: the most a perfect tracker could find |
| **After filters, after cap** | Reachable once the ball stage's filters, and then its cap, have run. The drop is what they cost |
| **Unavailable** | Share of all frames, whatever their label, where the tracker reports no ball |

`scout bench` gives two scores. The **detector's** takes the strongest candidate per frame, before any filter. The **tracker's** takes the `ball` table, made by the same code as the `ball` stage:

- **Settings:** the clip's own `ball`, `ball_path` and `pitch` settings, not the best threshold. The benchmark has the detector's candidates from a score of 0.05 up, whatever the settings say, and the motion blobs it finds in the extracted frames.
- **A reported ball** is any row whose state isn't "unavailable", so a filled position (`inferred`) counts, right or wrong.
- **Unavailable isn't an error rate.** On a frame where the ball is hidden, it is the right answer. Where the ball is visible, it lowers recall.
- **By zone:** recall, precision and unavailable, each over the zone's own frames.

It also compares **the detector alone with the detector and motion together**, whatever `ball.sources` says. Without `detect.motion.enabled` there is only the detector. For each, it gives the tracker's score and the reachable share, in total and by zone, after four steps:

| Step | Candidates left |
|---|---|
| **Found** | All of them |
| **Saved** | Those the `detect` stage would save. The drop is what `detect.motion.max_per_frame` costs |
| **After filters** | Those that pass the clip's own `ball` settings, without the cap |
| **After the cap** | Those the search gets. The drop is what `ball.max_candidates` costs |

These filters use the clip's own `ball.min_score`. The older "after filters" and "after cap" figures start at 0.05, so they are higher.

## Attack clips

`scout score-attacks` compares a game's clips with [a list of its goals and shots](data-model.md#labels). Goals and shots are counted apart.

| Term | Definition |
|---|---|
| **With a clip** | The time on the list is inside a clip, edges included |
| **Near** | Outside every clip, but at most `scoring.near_s` from one. A person has to look at that clip. It never counts as having a clip |
| **Without a clip** | Farther than that from every clip |
| **Left to watch** | The total time of the clips, as a share of the video |

- **Only the time is compared.** An approximate time can fall inside the clip of another play and count as found. The command names the clip, so check it.
- **The list must not come from the clips.** Goals found by watching the clips can't show what the clips miss.
- **`near_s` is a choice, not a measurement.** It only decides what a person is asked to check.

The targets are in [the plan](plans/attack-clips.md#how-we-judge-it).

## Possession

`scout score-possession` compares the `possessions` table of a clip's last run with [labels written by a person](data-model.md#labels). It counts frames and shows them as seconds, in total and for each team and each player.

| Term | Definition |
|---|---|
| **Labelled** | Time when the labels say that someone has the ball |
| **Reported** | Time when the engine says that someone has it |
| **Right** | Time when both say the same team, or the same player |
| **Recall** | Right ÷ labelled |
| **Precision** | Right ÷ reported |

- **Nobody has the ball** where there is no label, so a possession reported there is wrong.
- **Not judged:** time labelled `unsure` is left out. Time with a team but no player is left out of the score by player only.
- **Team and player are scored apart.** A possession with an uncertain team isn't reported by team, which lowers recall and not precision. By player it still counts.
- **By player** needs a list that says who each tracklet of that run is. Without it, only teams are scored. A possession belongs to the person the list gives for the player's number, which is their first tracklet. So when linking joins two people, the second one's time counts against the engine.
- **No value:** a ratio with nothing to divide by is shown as `-`, not as 0.
- **Edges count.** Nobody marks the start and end of a possession to the frame, and there is no tolerance. Possessions are often about a second long, so small differences lower the score even when the engine is right.
- **It covers the whole clip,** not each zone.

## Tracking and linking

`scout score-players` compares the tracklets and players of a clip's last run with [the user's list of who is who](data-model.md#labels). The user plays in these games and is the judge. The list was made on one saved run. In each frame, a box of the last run takes the name of the box it overlaps in that run, if they share at least `scoring.same_box_iou` of their joint area. Each box gives its name to one other at most.

| Term | Definition |
|---|---|
| **List's named boxes found** | Share of the boxes with a name in the list's run that the last run has too. When it drops, the run lost people, and its other figures can look better than they are |
| **Run's boxes with a name** | Share of the last run's boxes that got a name. The rest isn't judged |
| **Tracklets per person** | How many tracklets each person found is in, on average. 1 is perfect. It shows how much tracking breaks |
| **Players per person** | The same with player numbers. The difference is what linking repaired |
| **Change of person** | A tracklet goes from one person to another, also with a stretch without a name between them |
| **Join** | Two consecutive tracklets of one player number. It is right if the person at the end of the first is the one at the start of the second, and wrong if it is someone else |
| **Cut** | A place where a tracklet was cut because the shirt changed colour. It is right if someone else comes after it, and wrong if it is the same person |

- **Not judged:** `?`, an empty name and a tracklet missing from the list give no person. A join or a cut with no person at its edge is counted apart.
- **Short stretches don't count.** A name, or a hole, shorter than `scoring.min_stretch_s` is ignored: people who overlap can swap names for a few frames, and nobody marks a change to the frame. A tracklet with only short ones counts for the longest.
- **A tracklet that changes person counts for each of them,** so changes raise both figures per person.
- **Read changes, cuts and joins together.** A cut can turn a change of person into a wrong join, if linking then joins a part to someone else. A wrong cut leaves one person as two players. In runs from before linking knew the cuts, it could also join the two parts again.
- **Every name is a person,** also one the user gave to someone who isn't playing.
- **No value:** a figure with nothing to divide by is shown as `-`.

## Benchmark procedure

```bash
uv run scout bench clip01 --model rfdetr-small@1280
```

1. It runs on the extracted JPEG frames, not on the video, because decoding again can shift results slightly.
2. Results go to the clip's `benchmark/results.json`, with the weights' hash. The tracker's are under `tracker`, and the comparison of the two sources under `sources`.
3. Copy numbers worth keeping into a new file in `evidence/`.

To compare one full-width pass with [overlapping tiles](stage-contracts.md#detect), name both. Each keeps its own result and candidates file:

```bash
uv run scout bench clip01 --model rfdetr-small@1280 --model rfdetr-small@1280+5tiles
```

### WASB

WASB is a ball model that looks at 3 frames at a time. It runs in the benchmark only, and its published weights are [for measuring only](decisions/028-wasb-weights.md). To compare it with the detector, name both:

```bash
uv run scout bench clip01 --model rfdetr-small@1280 --model wasb@900:<weights file>
```

- **The name** is `wasb[@<window width>]:<weights file>`. The network takes 512x288 pixels, so it looks at overlapping windows of the frame. Without a width they are 512 px wide, at the frame's own scale. Wider windows are shrunk: fewer of them, so faster, but the ball gets smaller.
- **Weights of our own** were trained on windows of one width, `window_px` in their `training.json`. Use that width: [training WASB](stage-contracts.md#training-wasb).
- **Windows** cover all that `detect.crop_top` leaves, and neighbours share at least a fifth. A ball that two of them see counts once, with the stronger heat.
- **Each frame gets its heat once,** in groups of 3 in order. A clip needs at least 3 frames.
- **A candidate** is a group of touching pixels with heat above 0.1, and its score is its highest heat. WASB's authors start at 0.5 and rank by the sum of the heat, so our ranking differs from theirs.
- **In the results** WASB takes the detector's place: its candidates have the source `detector`, with no size, and there is no figure for people. Its scores don't mean the same as the detector's, so compare what is reachable, and the tracker.

**A model or tracker goes in only if** it beats the current one on the tune clips, by more than the spread between games, without losing a zone. On one clip, differences of a few points are noise.

**Parity check.** After changing `rfdetr`, `torch` or the detection code, `rfdetr-small@1280` on clip01 must match the lab result within one frame: [figures](evidence/2026-12-detector-benchmark.md). Run it on the Mac's GPU: [on the CPU it doesn't match](evidence/T202.md#the-run-on-the-cpu).

## Identity, events and review

Not measured yet. [Possession](#possession) has a command but no labelled game. Definitions to use:
- **Identity:** IDF1 or HOTA, and ID switches per minute.
- **Events:** precision and recall for the event, and separately for its author.
- **Review:** minutes of human work per 60 minutes of video, against today's manual method.

## Blind test for frontier models

To compare models that analyse a clip by themselves:

1. Use the same clips, prompt and effort, and at least two runs each, because results vary.
2. Give each run a new, empty workspace with only what it may see. No labels, earlier results or notes.
3. Turn off web access. Afterwards, check the transcript for reads outside the workspace.
4. Score the ball against reviewed labels. Where only two models agree, call it agreement, not accuracy.
5. The user rules on events and teams. A guess the user confirms counts as correct.
6. Record run time, cost as paid, and list price.
