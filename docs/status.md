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
- Looking at every frame, not 5 per second, finds a little more, and the targets still aren't met: [numbers](evidence/2026-12-every-frame.md).
- Decided from the first half: mark only the goal mouths, not the area in front of them.

## Done for games in several files

- `scout games add` takes a game's files in playing order. Detection, goal marking and the overlay read them as one timeline: [check](evidence/T101.md).
- Attack clips and label frames too, including a clip that starts in one file and ends in the next: [check](evidence/T102.md).

## Done for training data (M1)

- `scout clip` cuts a clip for labelling from a game, at a constant 30 fps, and adds it to `data/`: [check](evidence/T108.md). It starts on the right frame also when a file's video starts after its sound, and so do attack clips: [check](evidence/T120.md).
- `scout games split` gives every game a place, train, tune or holdout, and the commands that tune or train refuse holdout games: [check](evidence/T107.md), [why this way](decisions/023-game-split.md). It ran on `data/` on 2026-12-25: 38 train, 5 tune, 5 holdout. A video replaced under the same name is no longer forgotten: [check](evidence/T124.md). If videos were moved between games' folders, the message says what to do: [check](evidence/T126.md).
- `scout moments` cuts the moments to label in a game, evenly spaced and without looking at the video: [check](evidence/T109.md), [why this way](decisions/024-moments-to-label.md). All readable games are cut: [amounts](evidence/T110.md).
- `scout draft` lets Opus draft the ball labels of clips. [Check](evidence/T111.md), [one real draft](evidence/T112.md), and [fifty bursts and the tune clips](evidence/2026-12-first-bursts.md). Its folder, temporary files included, is removed even when it is interrupted: [check](evidence/T119.md). That holds during the removal too, and a folder that can't be removed no longer stops the other clips: [check](evidence/T124.md).
- `scout label` takes several clips, plays each with a few seconds of its game around it and the label's mark on top, and one key confirms the rest as the draft says: [check](evidence/T123.md). The user reviewed nine clips with it.
- `scout export` writes a clip's reviewed ball labels as COCO, for box detectors: [check](evidence/T115.md). Every ball gets [the same box](decisions/018-ball-box.md). It refuses clips of tune and holdout games: [check](evidence/T122.md).
- `scout export --format wasb` writes the same labels for WASB: [check](evidence/T116.md). WASB's own reader opens the folder.

## Done for the ball tracker (M2)

- `scout bench` scores the tracker too, with the share of frames where it says "unavailable". Today's baseline has [a score on clip01](evidence/T202.md).
- The offline path search exists as a function, `best_path`. On clip01 it beats the baseline, except in the air: [check](evidence/T203.md).
- The `ball` stage uses it, and so do `scout bench` and `scout attacks`. Short gaps are filled and marked `inferred`, and a filled position gives nobody possession. **The attack clips didn't get better:** the game of 2026-11-11 has as many goals and shots with a clip as before, and at a few looks per second the search chooses almost the same balls as the baseline: [check](evidence/T204.md).
- The tracker can use motion blobs beside the detector's candidates, and `scout bench` compares the two by zone. **On clip01 motion helps the tracker little:** the ball is among the candidates far more often, but the search finds only a few more, none in the air, and reports many more wrong balls. The default is still the detector only: [check](evidence/T205.md).
- **On the ten tune clips neither motion nor the roof crop goes in.** Motion adds little and is wrong more often, and the crop loses high balls. The tracker already uses nearly all that the detector gives it, so the next gain has to come from training: [numbers by zone and by game](evidence/T206.md).
- The rule that links broken tracks exists as a function, `link_tracklets`: [a rough check](evidence/T210.md).
- The `linking` stage uses it in every `scout run`, and saves which player each tracklet belongs to. The joins it wasn't sure about are the `id_switch` items of the review queue. The overlay shows the player's number beside the tracklet's, such as `#29 P10`: [check](evidence/T211.md).
- Possession and events go by linked player, so a joined track no longer looks like a pass to oneself. On tabela and longer_video at every frame that changes little: [check](evidence/T212.md). A run from before this needs `scout run` again before `scout score-possession`. Detection isn't redone.
- `scout score-players` scores tracking and linking against the user's list of who is who, also for a run the list wasn't made on. **People are still split into several "players", and both clips have wrong joins and tracklets that change person:** [numbers](evidence/T214.md).

- The `cuts` stage cuts a tracklet where the shirt changes colour for good, and every later stage uses the parts. **On both clips most changes of person inside a tracklet are gone:** [numbers](evidence/T216.md), [why a stage](decisions/022-cut-by-colour.md). The next `scout run` of each game redoes `teams` and what follows it once, but not detection or tracking.
- Linking never puts the two parts of a cut in one player again. **There are fewer wrong joins on both clips, but a wrong cut now stays,** and most of the wrong joins left are where the list of who is who contradicts itself: [numbers and reasons](evidence/T217.md). The next `scout run` of each game redoes `linking` and what follows it once.

## Done for WASB (M2)

- `scout bench` runs WASB next to the detector, with a name such as `wasb@900:<weights>`. No other command does. With its published weights on clip01, on the CPU, it finds fewer balls than the detector, but some in the air that the detector misses: [check](evidence/T207.md). On the tune clips it finds [far too little to be added](evidence/T208.md). Those weights are [for measuring only](decisions/028-wasb-weights.md).

## Done for corrections (M4)

- What a person says about an event or a player's team goes in `corrections.jsonl`, and every `scout run` applies it. A corrected event is `reviewed`, and stays so with other settings and other player numbers: [check](evidence/T404.md), [why it works this way](decisions/020-applying-corrections.md). The next `scout run` of each game redoes `events` and what follows it once, but not detection.
- The review queue starts with the doubts whose answer could change the most events, and each row says why it is there: [check](evidence/T403.md), [why this order](decisions/021-review-order.md). A short track that linking joined now says how many events may depend on it, not that none does: [check](evidence/T408.md). The next `scout run` of each game redoes `review` and `report` once.
- `scout review <game>` plays the seconds behind each doubt, with the people in doubt marked, and saves yes, no or "I don't know": [check](evidence/T405.md), [why this way](decisions/025-answers-to-doubts.md). **Nobody has used the page in a browser yet.** It refuses runs from before the `cuts` stage, so tabela and longer_video need `scout run` again first. Detection isn't redone.

## Done for the final score (M3)

- `scout score-possession` scores who had the ball, by team and by player, against labels a person writes: [check](evidence/T311.md). No game has possession labels yet: that is T312.

## Done for upkeep

- `scout clean` lists the run folders that no current run uses, and removes them only with `--remove`: [check](evidence/T901.md). It hasn't removed anything in `data/` yet.

## Done for the trained detector (M3)

- A model name such as `rfdetr-small@1280+5tiles` runs the detector on overlapping tiles, and `scout bench` compares it with the single full-width pass. On clip01 it ran on the CPU only, so the figures don't decide: [check](evidence/T302.md). The default is still the single pass. T304 decides, with trained weights.
- `scout training-set` cuts the training crops out of the reviewed bursts of the train games, `scout train` trains RF-DETR Small on them, and [a notebook](../notebooks/train_rfdetr.ipynb) runs that on Colab. `scout bench` loads the weights: [check](evidence/T301.md), [why this way](decisions/027-first-ball-training.md). **It hasn't run on Colab yet:** that is T303.
- The same two commands train WASB on the same clips, with `--format wasb` for the set, and [a notebook](../notebooks/train_wasb.ipynb) runs that on Colab: [check](evidence/T305.md), [why this way](decisions/029-wasb-training.md). It starts from nothing, not from the published weights. **It hasn't run on Colab yet:** that is T306.
- In both notebooks, training again in the same session can't give back the weights of the training before: [check](evidence/T126.md).

## Done for the tests of the benchmark and of the training

- Six findings about missing tests have them now: how the boxes of tiles are joined, what WASB's network computes, and which images its training uses, and how. Each test fails with the wrong code its finding describes, and no product code changed: [check](evidence/T125.md).

## Done for the tests of the engine

- Ten findings about missing tests of events, cuts, corrections, the score of players, the game split and `scout moments` have them now. Each wrong version tried fails a test, and no product code changed: [check](evidence/T127.md).

## Done for the GPU (M1)

- `scout speed` times batches, half precision and TensorRT, and how long the detector waits for frames: [check](evidence/T117.md). It has only run on this Mac's CPU. TensorRT has never been built.

## Next step

- **The user, now:** try the page of T405: `scout run tabela`, then `scout review tabela`. Only its server and its clips have tests: [what to look at](evidence/T405.md#to-try-by-hand). Timing a full game is T406, which waits for T402.
- **The user, when possible:** the original of `GO010915.MP4`, of 2026-09-02, which [can't be read](evidence/T109.md#two-recordings-to-copy-again). OneDrive has the same size, so copying it again won't help. 2026-09-23 has two frame rates. Both games are train, and are left out of the cutting for now.
- **The user, next:** T215, setting DP-03, the ball recall that ends M3. The numbers to set it from are [today's, by zone and by game](evidence/T206.md). The first training (T303) waits for it, and for a paid Colab.
- **The user, before T313:** T114. The 10 holdout clips are drafted and wait for a review.
- **Nothing to do for the training bursts:** 50 are [reviewed](evidence/2026-12-first-bursts.md#the-second-batch-and-the-tune-clips), and the first training [uses those](decisions/026-first-training-set.md). The other 94 (T121) wait for its result.
- **The user, after T124 is approved:** mark its eight rows in [FINDINGS.md](FINDINGS.md) as `virou T124`: [which ones](evidence/T124.md#rows-to-mark-in-findingsmd). Flexus lets only a person change a row. After T125, do the same with its six, as `virou T125`: [which ones](evidence/T125.md#rows-to-mark-in-findingsmd). After T126, with its three, as `virou T126`: [which ones](evidence/T126.md#rows-to-mark-in-findingsmd). After T127, with its ten, as `virou T127`: [which ones](evidence/T127.md#rows-to-mark-in-findingsmd).
- **Claude, with [Flexus](flexus.md):** no task is ready after T127. The others that are left wait for the user, or for T104. One test of T301 needs the training packages, which are installed on this Mac: `uv sync --group train`. A plain `uv sync`, as in `make setup`, removes them, and the test is skipped. WASB's published weights, and the first look's script, are in `data/experiments/2026-12-25-wasb-clip01/`. T104 needs the internet, so it isn't for Flexus, and matters less now that every game is on the drive.
- **The user, before T306:** may WASB's training start from its published weights? They have no licence, and the dataset behind them is for non-commercial research only: [what was read](evidence/T207.md#licences). Today the training starts from nothing. A yes needs a small new task.
- **The user, when possible:** run WASB on clip01 on the Mac's GPU, which also puts the result in `data/`: [the command](evidence/T207.md#limits).
- **The user, for M1:** T118, renting an L4 for [the speed test](evidence/T117.md#for-t118).
- **The user, for M2:** five doubts left in [who is who](evidence/T213.md#limits): the four listed there, and a new one on tabela, where #28 and #47 are one person from 24.5 to 25.3 s, in shirts of different colours. They decide whether [most of the wrong joins left](evidence/T217.md#why-a-cut-makes-other-wrong-joins) are really wrong.

## Pending decisions

They are in [CLAUDE.md](../CLAUDE.md#pending-decisions). None blocks attack clips.

## Known gaps

| Gap | Task |
|---|---|
| Attack clips miss some goals and more than half of the listed shots: [numbers](evidence/T003.md). The path search [didn't change that](evidence/T204.md) | Training: T303 |
| Attack clips have only been tried on full games at one venue. The game of 2026-09-09 is at another one, by its picture | None yet |
| Footage must be on a local drive. All of the 2026 games are on the external one, copied from OneDrive by hand | T105 |
| The copy of the labels on the Mac, in `../scout-amador-backup`, is made by hand | None yet |
| Nothing has run on Linux or CUDA. The lockfile covers it, untested | T118 |
| At a few looks per second the path search fills no gaps, and mostly picks the strongest candidate: [why](evidence/T204.md#what-the-divided-price-does) | None yet |
| Motion candidates are saved but not used by default. With them the search [still misses more than half of the balls in the air](evidence/T206.md), though it is nearly always there | Try again with trained weights: T304 |
| A wrong join hides a real pass, and nothing warns about it: [how many there are, and why](evidence/T217.md) | None yet |
| `scout clean --remove` removes the run a list of who is who was made on, once the last run has other tracking settings. `scout score-players` then can't use the list: [limits](evidence/T214.md#limits) | None yet |
| A wrong cut leaves one person as two players, and nothing asks about it or can undo it: [what it costs](evidence/T217.md) | None yet |
| A tracklet can still change person midway where the shirt doesn't show it, such as between players of one team: [what is left](evidence/T216.md) | None yet |
| The score commands refuse holdout games, so there is no way yet to give the final score on them | T313 |
| The training notebooks, for RF-DETR and for WASB, have never run on Colab | T303, T306 |
| Answers about tracks and stretches without the ball are saved, but no stage applies them, so those doubts stay in the queue: [why](decisions/025-answers-to-doubts.md) | None yet |
| Only the servers behind the web pages have tests. The pages themselves are checked by hand | None yet |

## Known problems

None open.
