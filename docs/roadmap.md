# Roadmap

Milestones in order, without dates: the older week-by-week plan assumed a full-time computer vision developer. Gates D0–D4 are in [risks-and-hypotheses.md](risks-and-hypotheses.md#investment-gates). Where we are now is in [status.md](status.md).

## M0 Foundation

The repo, the docs, the prototype ported to stages, and tests.

**Done when** the benchmark matches the lab, and a clip runs end to end.

## First feature: attack clips

Comes before M1. A clip each time the ball gets near a goal, over a full game, with the untrained detector: [the plan](plans/attack-clips.md). The code is built, and so is the clip cutter that M1 also needs.

**Done when** one full game is scored against its list of goals and shots, and we have decided what to do next with it.

## M1 Data

- OneDrive adapter and a game registry with the 30/5/5 split, including games in several files.
- Clips for labelling at a constant 30 fps, with the cutter built for attack clips.
- `scout draft <clip>`: runs Opus 5.6 in a clean workspace with a prompt that states the import format, then imports the result. **First check:** on clip01 it still matches the labels.
- Measure how much of the subscription limit one clip uses, before drafting in bulk.
- A 5-minute speed test on an L4: half precision, batching, TensorRT, and whether the GPU waits for frames.
- Export to COCO and to WASB's format.

**Done when** there are about 4,000 labelled training frames, as roughly 130 one-second bursts with at least 4 from each of the 30 train games, and labelled clips for the holdout games.

## M2 Tracking without training

- Ball experiments E0–E2, below.
- The linking stage for players.

**Done when** the ball tracker's gain holds on the 5 tune games, DP-03 is set from those numbers, and linking is measured on tabela and longer_video.

## M3 Ball model v1

- Experiments E3 and E4, and E5–E6 only if their conditions are met.
- A Colab notebook that installs this package and trains with it.
- One final score on the holdout games, with possession on top.

**Done when** the holdout score meets DP-03 and possession accuracy is known.

## M4 Full game

- The GPU container, and one full game from start to finish with time and cost measured, including a run stopped and resumed partway.
- A review queue for a whole game, with the review time measured (K08).

**Done when** gate D2 can be decided.

## M5 Active learning

The v1 ball model drafts labels in place of Opus, and people review only uncertain frames. Then v2.

## Ball experiments

All use the same clips, the hit rule in [evaluation.md](evaluation.md), and results by zone. Holdout games stay untouched.

| # | Experiment | Go on if |
|---|---|---|
| E0 | Test base: two 15 s clips from each of the 5 tune games, cut from the original 1080p files, with hidden frames marked. Opus drafts them; allow up to 15 minutes each | Always needed |
| E1 | No training: roof crop, motion as a second source, the cap, and the offline search with "unknown" | The gain on clip01 holds across the 5 games, and the crop doesn't lose high balls |
| E2 | No training: WASB with its published soccer weights, on crops at native scale | It adds correct candidates in the air or far away that E1 misses |
| E3 | Train RF-DETR Small on crops of the pitch. Compare one full-width pass with overlapping tiles, same weights | Tiles stay only if they beat the single pass after tracking |
| E4 | Train WASB on the same clips | It beats E3 in the air or far away |
| E5 | Train D-FINE-S, only if E3 beats E4 and detection is still the limit | It beats RF-DETR Small by more than the spread between games |
| E6 | Merge the candidates of E3 and E4, only if they fail on different frames | Together they beat each alone |

**E1 has a starting point:** the path search behind [these results](evidence/2026-12-ball-experiments.md#the-path-search).

Put off: adaptive detection (it saves cost, which isn't the bottleneck), optical flow, and TrackNetV3.

## Later

Each is a new stage or a layer above games: [where they plug in](architecture.md#where-later-features-plug-in).
- Calibration, then distance, speed and heatmaps.
- Statistics and profiles per player.
- Highlights beyond attack clips.
- Line-ups and identity across games, then balanced teams.
- The app.

**When a Codex subscription is available:** compare Astra with Opus 5.6, using the blind test in [evaluation.md](evaluation.md#blind-test-for-frontier-models).
