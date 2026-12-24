# Attack clips from every frame

**2026-12-24, M1 Mac, part 2 of the game of 2026-11-11.** `scout attacks` looks at 5 frames per second. Question: does it find more goals and shots if it looks at all 30?

**Result:** a little more, for 6 times the frames, and no rule we tried meets [the targets](../plans/attack-clips.md#how-we-judge-it). We didn't run part 1.

| Rule | Goals | Shots | Clips | Left to watch | By chance: goals, shots |
|---|---|---|---|---|---|
| **5 looks per second, the default** | **5 of 8** | **4 of 12** | **21** | **30%** | 2.2, 3.4 |
| Every frame, 3 sightings (the default) | 6 | 9 | 31 | 51% | 3.7, 6.0 |
| Every frame, 6 sightings | 6 | 8 | 28 | 40% | 2.9, 4.5 |
| Every frame, 9 sightings | 6 | 6 | 22 | 34% | 2.4, 3.9 |
| Every frame, 18 sightings | 5 | 4 | 18 | 27% | 2.0, 3.2 |
| Every frame, 30 sightings | 5 | 2 | 12 | 20% | 1.5, 2.3 |
| Every frame, minimum score 0.20 | 6 | 8 | 28 | 42% | 3.0, 4.8 |
| Every frame, minimum score 0.30 | 6 | 7 | 26 | 35% | 2.5, 4.1 |
| Every frame, minimum score 0.40 | 6 | 6 | 25 | 29% | 2.1, 3.4 |
| Every frame, minimum score 0.30 and 9 sightings | 5 | 4 | 18 | 22% | 1.7, 2.6 |

"By chance" is what the same clips find when they are moved to a random place in the video, on average over 300 tries.

- **With the default rule, much of the gain is chance:** it keeps half of the video.
- **For about the same time to watch,** a minimum score of 0.40 finds 1 more goal and 2 more shots than today.
- **With the area in front of the goal,** every frame finds 7 goals and 6 to 10 shots, for 41% to 64% to watch.

## Method

- The code of commit `7fe75f5`, with `attacks.looks_per_second: 30`. The other settings were the defaults, and the variants reuse the same detections.
- 29,592 frames at about 3.6 per second, in 2 h 21 min with the clips.
- The list, the regions and the 10 s margin are [T003's](T003.md#method). The results and the script are in `data/experiments/2026-12-24-part2-every-frame/`.

## Limits

- **20 moments, and 16 rules tried on them.** A difference of one or two can be luck. No setting was changed.
- **T003's limits hold here too:** one game, approximate times, and it can't be a holdout game.
