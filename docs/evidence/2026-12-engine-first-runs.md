# First runs of the ported engine

**2026-12-22, M1 Mac, default settings: RF-DETR Small @1280, baseline ball tracking, no training.** These runs show that the engine works from start to finish. They say little about quality.

| | clip01 | tabela, seconds 2–14 |
|---|---|---|
| Frames | 247 | 360 |
| Tracklets | 18 | 17 |
| Tracklets without a team | 4 | 5 |
| Frames where a ball is reported | 44% | 83% |
| Possessions | 3 | 11 |
| Candidate events | 2 | 10 |

- **A reported ball is not a found ball.** On clip01 the baseline reports a ball in 44% of frames, but the detector's recall there is only 24% ([benchmark](2026-12-detector-benchmark.md)).
- **The ceiling fixture on tabela is gone.** All 117 detector candidates in the top 200 px were dropped as fixtures. In this excerpt, the reported ball is within 20 px of Opus's track in 250 of the 266 frames where both have one. That is agreement with an unreviewed draft, not accuracy, and the ball is close to the camera for most of it.
- **Speed of `detect`:** about 3.3 frames per second on clip01, including the torso histograms and motion. Every later stage took 0.1 s or less.
- **Motion:** nearly every frame of clip01 reaches the limit of 60 saved blobs. E1 has to check that the limit doesn't cut off the ball.

**Caching and chunks,** on clip01 in 3-second chunks:

| Action | What ran |
|---|---|
| Run again | Nothing |
| Change a `teams` setting, with the video moved away | `teams`, `possession`, `events`, `review`, `report` |
| Delete one file of chunk 2 | That chunk, then every later stage. All ten tables were identical to the first run |
