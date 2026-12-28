# Evidence

Dated measurements. A measured number lives here and nowhere else: other docs link to it.
Don't edit an old result. Add a new file, or a dated section, when something is measured again.

| File | What was measured |
|---|---|
| [2026-12-detector-benchmark.md](2026-12-detector-benchmark.md) | Stock detectors on the labelled clip, and parity of this engine with the lab |
| [2026-12-engine-first-runs.md](2026-12-engine-first-runs.md) | The ported engine on two clips: output, caching and chunks |
| [2026-12-ball-experiments.md](2026-12-ball-experiments.md) | Roof crop, tiling and offline tracking, without training |
| [2026-12-attack-clips.md](2026-12-attack-clips.md) | Finding attacks from the ball near a goal, on two clips and one full half |
| [2026-12-opus-drafting.md](2026-12-opus-drafting.md) | Opus 5.6 and Astra 6.3 analysing clips |
| [2026-12-mac-speed.md](2026-12-mac-speed.md) | Time per step on the M1 Mac |
| [2026-12-gpu-costs.md](2026-12-gpu-costs.md) | GPU prices and the cost of a game (estimates) |
| [T003.md](T003.md) | Attack clips on a full game: goals and shots found and missed |
| [2026-12-every-frame.md](2026-12-every-frame.md) | Attack clips from every frame, not 5 per second, on half of that game |
| [2026-12-wasb-first-look.md](2026-12-wasb-first-look.md) | WASB's published soccer weights on clip01, outside the benchmark |
| [T110.md](T110.md) | The moments cut from every readable game: amounts, size and time |
| [2026-12-first-bursts.md](2026-12-first-bursts.md) | The first fifty bursts and the ten tune clips drafted by Claude: what the user changed in the review, and the cost |
| [T112.md](T112.md) | A test draft of clip01 by Claude: agreement with the labels, time and share of the limit |
| [T202.md](T202.md) | The ball tracker's baseline on clip01, by zone |
| [T203.md](T203.md) | The offline path search on clip01, by zone and by setting |
| [T204.md](T204.md) | The path search in the `ball` stage: attack clips before and after, clip01, and its speed |
| [T205.md](T205.md) | Motion as a second source of candidates on clip01, by zone, and what the caps cost |
| [T206.md](T206.md) | Today's ball tracker on the ten tune clips, by zone and by game, and what motion and the roof crop change |
| [T208.md](T208.md) | WASB's published weights on the same clips, and the balls only it finds |
| [T210.md](T210.md) | The linking rule on tabela and longer_video, against unreviewed drafts |
| [T211.md](T211.md) | The linking stage on tabela and longer_video, at every frame |
| [T212.md](T212.md) | Possession and events of tabela and longer_video by tracklet and by linked player |
| [T301.md](T301.md) | The first training set: crops and games on each side. A training of 5 steps, only to check that it works |
| [T305.md](T305.md) | WASB's first training set: samples and games on each side. A short training, only to check that it works |
| [T302.md](T302.md) | One full-width pass and 5 overlapping tiles on clip01, by zone, on the CPU |
| [T207.md](T207.md) | WASB's published weights next to the detector on clip01, by zone, on the CPU, and the licences |
| [T403.md](T403.md) | The order of the review queue on tabela and longer_video |
| [T404.md](T404.md) | Corrections to events and teams: what checks them, and the limits. No measurement |
| [T213.md](T213.md) | Who each tracklet is on tabela and longer_video, by the user, and a first look at tracklets that change person |
| [T214.md](T214.md) | Tracking and linking on tabela and longer_video against the user's list: tracklets per person, changes of person, wrong joins |
| [T216.md](T216.md) | Cutting tracklets where the shirt changes colour, on tabela and longer_video: changes of person left, wrong cuts, wrong joins |
| [T217.md](T217.md) | Linking that never joins the two parts of a cut again, on tabela and longer_video: joins before and after, and why the wrong ones left happen |
| [T107.md](T107.md) | How many games there are, and how many got each place in the split |
| [T109.md](T109.md) | The moments to label in one real game, with their time and size, and an estimate for all the games |
| [T405.md](T405.md) | The clips behind every doubt of tabela and longer_video: how many, and the time and space they take |
| [T408.md](T408.md) | The review queue of tabela and longer_video before and after the new text for joined short tracks |
| [T120.md](T120.md) | When the video starts in every recording, and whether files that start on time are cut as before |
| Other `Txxx.md` | One for each task done with [Flexus](../flexus.md): what was checked, and the limits |

The clips:

| Clip | Length | Size | Origin |
|---|---|---|---|
| clip01 | 8.2 s, 247 frames, 30 fps | 2334x1160 | Enlarged screen capture of a 1080p game |
| tabela | 49.2 s, 1476 frames, 30 fps | 1920x1080 | Cut from a game |
| longer_video | 54.0 s, uneven frame rate | 2424x1318 | Screen recording; converted to a constant 30 fps for the engine |
| go010934 | 26 min, 46,838 frames, 29.97 fps | 1920x1080 | One full half of a game, from the file `GO010934.MP4` |
| 2026-11-11-part1, 2026-11-11-part2 | 34.7 and 16.5 min, 29.97 fps | 1920x1080 | A full game, in the two files the camera made |

## Where the clips come from

Confirmed by the user on 2026-12-24. None of these games can be a holdout game ([splits](../evaluation.md#splits)).

| Clip | Game |
|---|---|
| clip01 | 2026-12-13, in daylight at another venue |
| tabela | 2026-12-16 |
| longer_video | 2026-12-09 |
| go010934 | 2026-12-09, the second file |

This corrects [the first half's limits](2026-12-attack-clips.md#one-full-half), which say that go010934 isn't from the game longer_video came from.
