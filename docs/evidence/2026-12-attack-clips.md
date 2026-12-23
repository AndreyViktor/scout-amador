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
