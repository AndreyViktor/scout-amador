# Roadmap

Milestones in order, without dates: what each one is for, and when it is done. The tasks that get there, each sized for one Claude session, are in [TASKS.md](TASKS.md). Gates D0–D4 are in [risks-and-hypotheses.md](risks-and-hypotheses.md#investment-gates). Where we are now is in [status.md](status.md).

## M0 Foundation

The repo, the docs, the prototype ported to stages, and tests.

**Done when** the benchmark matches the lab, and a clip runs end to end.

## First feature: attack clips

Comes before M1. A clip each time the ball gets near a goal, over a full game, with the untrained detector: [the plan](plans/attack-clips.md). The code is built, and so is the clip cutter that M1 also needs. [Tasks](TASKS.md#attack-clips).

**Done when** one full game is scored against its list of goals and shots, and we have decided what to do next with it.

## M1 Data

Labelled frames from our own games: take them from the external drive, [split them](evaluation.md#splits), cut clips, let Opus draft the labels, review them, and export them for training. The first speed test on an L4 is here too, because the cost of a game is still an estimate. [Tasks](TASKS.md#m1-data).

**Done when** there are 50 labelled one-second bursts spread over the train games, [enough for the first training](decisions/026-first-training-set.md), and labelled clips for the holdout games. The other 94 bursts wait for its result.

## M2 Tracking without training

How far the ball gets without training, in experiments E0–E2 below, and broken tracks linked into players. [Tasks](TASKS.md#m2-tracking-without-training).

**Done when** the ball tracker's gain holds on the 5 tune games, [the ball goal](decisions/030-ball-goal.md) is set from those numbers, and linking is measured on tabela and longer_video, which [is done](evidence/T214.md).

## M3 Ball model v1

A ball detector trained on our labels: experiments E3 and E4, and E5–E6 only if their conditions are met. Then one final score on the holdout games, with possession on top. [Tasks](TASKS.md#m3-ball-model-v1).

**Done when** the three trainings are measured, the best one has its holdout score next to [the ball goal](decisions/030-ball-goal.md), and possession accuracy is known. A score below the goal doesn't hold M3 back: it becomes a known gap.

## M4 Full game

One full game from start to finish on a rented GPU, with its time and cost, and its doubts reviewed by a person, with that time measured too (K08). [Tasks](TASKS.md#m4-full-game).

**Done when** gate D2 can be decided.

## M5 Active learning

The v1 ball model drafts labels in place of Opus, and people review only uncertain frames. Then v2. [Tasks](TASKS.md#m5-active-learning).

## Ball experiments

All use the same clips, the hit rule in [evaluation.md](evaluation.md), and results by zone. Holdout games stay untouched.

| # | Experiment | Go on if |
|---|---|---|
| E0 | Test base: two 15 s clips from each of the 5 tune games, cut from the original 1080p files, with hidden frames marked. Opus drafts them; allow up to 15 minutes each | Always needed |
| E1 | No training: roof crop, motion as a second source, the cap, and the offline search with "unknown" | The gain on clip01 holds across the 5 games, and the crop doesn't lose high balls |
| E2 | No training: WASB with its published soccer weights, on crops at native scale | It adds correct candidates in the air or far away that E1 misses |
| E3 | Train RF-DETR Small on crops of the pitch. Compare one full-width pass with overlapping tiles, same weights | Tiles stay only if they beat the single pass after tracking |
| E4 | Train WASB on the same clips | It beats E3 in the air or far away |
| E3 or E4 again | Train the better of the two on all the reviewed bursts | Always done: [why](decisions/030-ball-goal.md) |
| E5 | Train D-FINE-S, only if E3 beats E4 and detection is still the limit | It beats RF-DETR Small by more than the spread between games |
| E6 | Merge the candidates of E3 and E4, only if they fail on different frames | Together they beat each alone |

**E1 has a starting point:** the path search behind [these results](evidence/2026-12-ball-experiments.md#the-path-search).

Put off: adaptive detection (it saves cost, which isn't the bottleneck), optical flow, and TrackNetV3.

## After the ball

Agreed with the user on 2026-12-30. These come after M3, in this order. They have no tasks yet, and don't change the order of M3 to M5.

1. **A higher camera, tried on one game.** Players should hide each other less, which helps identity. It is a first look at the gain, before talking to any venue. The models trained on today's footage have to be measured again on the new angle, and maybe trained on some of it.
2. **Pitch calibration.** It opens distance, speed and heatmaps: [what it needs](decisions/014-pixel-coordinates.md).
3. **Identity through a whole game.** The engine joins what it is sure of, and a person confirms the doubts by name. Two things to try, on the clips with a list of who is who:
   - Clothes other than the vest, height and skin colour, in a temporary profile of each player, from the most reliable cue to the least, [within limits](decisions/031-telling-players-apart.md).
   - A language model that reads images, answering the review queue before a person does. It sees only the seconds behind each doubt, its answers are suggestions, and it is Claude or an open model on our Mac or a rented GPU ([privacy](risks-and-hypotheses.md#privacy)).
4. **Statistics per player,** on top of 2 and 3.
5. **Two cameras, as an option for partner venues.** Never required: [the product works with one](prd.md#out-of-scope). It needs the two videos synchronised, the two sides joined, and players followed from one to the other.

We keep training on the footage we have, which is the harder case. A better camera is a gain on top, not something to wait for.

## Later

Each is a new stage or a layer above games: [where they plug in](architecture.md#where-later-features-plug-in).
- Player profiles over time.
- Highlights beyond attack clips.
- Line-ups and identity across games, then balanced teams.
- The app.

**When a Codex subscription is available:** compare Astra with Opus 5.6, using the blind test in [evaluation.md](evaluation.md#blind-test-for-frontier-models).
