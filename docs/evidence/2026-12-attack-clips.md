# Attack clips: a first check

**2026-12-22, M1 Mac, RF-DETR Small @1280, no training.** Question: does today's ball detection see enough near the goals to find attacks?

**Result:** yes, on the only four attacks we could test. False clips, not missed attacks, are the first problem.

**Method**
- Clips: tabela (49 s) and longer_video (54 s), with one image region drawn by hand around each goal.
- The detector ran on every 6th frame, 5 times a second. The strongest candidate that isn't a fixture is the ball.
- Sightings in one region less than 2 s apart form one visit. A visit needs 2 or 3 sightings.
- A clip runs from 5 s before the visit to 3 s after it. Overlapping clips are counted once in "video left to watch".
- The attacks come from Opus's event lists: a goal and a shot in tabela, and two attacks in longer_video. An attack is found when a visit at the right goal comes within 1 s of it.

| Min score | Largest ball | Sightings needed | Looks per second | Attacks found | Visits | Video left to watch: tabela, longer_video |
|---|---|---|---|---|---|---|
| 0.10 (engine default) | any | 2 | 5 | 4 of 4 | 11 | 91%, 57% |
| 0.10 | any | 3 | 5 | 4 of 4 | 8 | 72%, 57% |
| **0.15** | **3% of frame height** | **3** | **5** | **4 of 4** | **6** | **57%, 57%** |
| 0.15 | 3% of frame height | 3 | 2.5 | 2 of 4 | 4 | 38%, 38% |
| 0.20 | 3% of frame height | 3 | 5 | 3 of 4 | 5 | 56%, 34% |

**What the false visits were**
- A throw-in close to the camera: the ball is drawn over the far goal in the image. Its size gives it away, 33–75 px against 9–32 px for nearly every other sighting.
- The ball being fetched after a goal or a wide shot.
- Defenders passing near their own goal.
- Weak, scattered detections.

**The rule on Opus's ball tracks** finds the goal and the shot in tabela, and one of the two attacks in longer_video. In the other one Opus has no ball position.

**Speed:** 516 frames in 146 s, or 0.28 s each. At 5 looks per second that is about 1.4 hours for a 60-minute game, against 8.7 hours for every frame.

**Limits**
- Four attacks in 103 seconds of video prove little. The regions and the settings were chosen on these same clips, so the table flatters the rule.
- The attacks come from unreviewed drafts.
- These clips were picked for their action. The share left to watch in a full game is unknown and could be much lower.

## The built version

**2026-12-23, M1 Mac, `scout attacks` with default settings,** which are the bold row above. Same clips, same regions, so this checks the code and not the quality.

| | tabela | longer_video |
|---|---|---|
| Known attacks inside a clip | 2 of 2 | 2 of 2 |
| Clips | 2 | 2 |
| Video left to watch | 57% | 57% |

- **Overlaps make long clips.** One longer_video clip lasts 21 s and covers both goals. One tabela clip holds the goal and the ball being fetched after it.
- **Same boxes at the lower rate:** on 4 s of tabela, all 318 people and 165 ball candidates on the shared frames were identical to a run on every frame.
- **Exact cuts:** the first frame of both tabela clips, and one 50 frames later, are the expected source frames. Sound is kept.
- **Time:** 74 s to detect tabela. Running it again takes 1 s.

## One full half

**2026-12-23, M1 Mac, go010934:** 26 minutes at 1080p, default settings, chosen before this video was seen. The user marked only the goal mouths.

**Result:** the user labeled all 23 clips. 19 show something useful, including seven goals, and 15% of the half is left to watch. Goals or shots without a clip are still unknown.

The table compares two ways to mark the goals, against the four goals on the scoreboard.

| Regions | Goals with a clip | Clips | Left to watch | Longest clip |
|---|---|---|---|---|
| **Goal mouths, as the user marked them** | **4 of 4** | **23** | **15%** | **14 s** |
| Goal and penalty area, drawn by Claude | 4 of 4 | 51 | 59% | 49 s |

- **Where the goals come from:** the scoreboard on the far wall changes four times, for goals at about 5:57, 8:17, 15:51 and 18:27. The user's labels confirm all four.
- **The board misses goals.** It doesn't change after 18:36, but the user labeled clips 19 (22:46), 20 (23:22) and 23 (25:51) as goals too. A goal with neither a board change nor a clip would still be unknown.
- **Some clips may come from a light reflection** in the left goal that the detector takes for the ball: 7, 12 and 13, going by Claude's notes on still frames. The user still saw a shot in 12 and a defense in 13. In 13 all three sightings are on one spot, so the rule may have found that play by luck. In 7 and 12 they move, so those may be the real ball.
- **Regions matter most.** Including the penalty area gives about four times as much to watch, and no more goals.
- **The third goal is the weakest:** few sightings, and its clip starts only about 3 s before the ball goes in.
- **Time:** 38 minutes to detect 7,807 frames, then 44 s to cut the clips.

### What the clips show

The user's labels, 2026-12-23:

| Label | Clips | Count |
|---|---|---|
| Goal | 3, 6, 11, 15, 19, 20, 23 | 7 |
| Shot, no goal | 4, 8, 12, 16 | 4 |
| Defense | 1, 2, 10, 13, 14, 21 | 6 |
| Ball out | 18, 22 | 2 |
| Nothing useful | 5, 7, 9, 17 | 4 |

**Would a stricter rule help?** No. Every useless clip has exactly 3 sightings, but so do a goal, two shots, two defenses and a ball out.

| Sightings needed | Clips | To watch | Useless clips | Goals kept | Shots kept |
|---|---|---|---|---|---|
| **3 (default)** | **23** | **238 s** | **4** | **7 of 7** | **4 of 4** |
| 4 | 13 | 150 s | 0 | 6 of 7 | 2 of 4 |
| 5 | 10 | 124 s | 0 | 6 of 7 | 1 of 4 |

- **The useless clips cost 35 seconds,** so the default stays at 3.
- **The detector's score doesn't separate them either.** The useless clips score 0.33 to 0.75, and the goal in clip 23 scores 0.18, the lowest of all.
- **Claude's drafts from stills** matched the user's label on 19 of 23 clips, including all seven goals. The user saw the drafts while labeling, which may have raised the match.

**Limits:** one half, and the same venue as the earlier clips. The user confirmed it isn't the game longer_video came from.
