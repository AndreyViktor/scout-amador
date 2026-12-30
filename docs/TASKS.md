# Tasks

What each milestone is for is in the [roadmap](roadmap.md). This is how we get there, and the only place that says how far each task is.

- **One task, one Claude session.** A task is one command, stage or module with its tests and docs, or one measurement. It ends with something that proves it. If it turns out bigger, split it here before going on.
- **Order:** top to bottom, once the tasks it depends on are done. The first digit of an ID is the milestone. 0 is attack clips, and 9 is any time.
- **M3 to M5 are a first cut.** Go over them again when M2's numbers are in.

| State | Meaning |
|---|---|
| `TODO` | Waits only for the tasks it depends on |
| `IN_PROGRESS` | A session is on it |
| `BLOCKED` | The user has to act. What to do comes after `[AGUARDA_HUMANO]`, "waiting for a person" |
| `DONE` | Finished, with a link to what proves it |
| `DEFERRED` | Only if its condition is met |

[Flexus](flexus.md), the task runner, reads this file. Keep the columns, the states and the marker, and link what proves a `DONE` task as `[Evidências](path)`, with exactly that word.

## Attack clips

The last two steps of [the plan](plans/attack-clips.md#steps).

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T001 | DONE | – | A command that scores a game's clips against a list of its goals and shots: which have a clip, which don't, and how much is left to watch. It sets the format of the list, and allows for approximate times | On go010934 it agrees with [the evidence](evidence/2026-12-attack-clips.md#one-full-half) for the goals on the scoreboard. A bad list is refused, with the line. [Evidências](evidence/T001.md) |
| T002 | DONE | – | Bring a second full game, ideally from another venue, and mark its goals. Write down its goals and shots with approximate times, in any format, without looking at the clips | The video and the list are on the data drive. [Evidências](evidence/T003.md#method) |
| T003 | DONE | T001, T002 | Run `scout attacks` on that game and score it. Check that the camera stays in place | Evidence says what was missed, next to [the targets](plans/attack-clips.md#how-we-judge-it). [Evidências](evidence/T003.md) |
| T004 | DONE | T003 | Decide with those numbers: good enough, change the rule, or start on the ball tracker | The decision is in an ADR. [Evidências](decisions/019-ball-tracker-next.md) |

## M1 Data

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T101 | DONE | – | A game in several files. `scout games add` takes them in order, and detection, goal marking and the overlay read them as one timeline | A video cut in two gives the same tables as the whole one. [Evidências](evidence/T101.md) |
| T102 | DONE | T101 | Attack clips and label frames from a game in several files, including a clip that starts in one file and ends in the next | The frames of that clip are the expected source frames, with sound. [Evidências](evidence/T102.md) |
| T103 | DONE | – | Install `rclone`, sign in to OneDrive, and say which games clip01, tabela, longer_video and go010934 come from | `rclone lsf` lists the games. [Evidências](evidence/README.md#where-the-clips-come-from) |
| T104 | TODO | T103 | Try cutting a clip through `rclone serve http`, without downloading the game: time, bytes read, and whether the frames are right | The numbers are in evidence, and [ADR-009](decisions/009-storage.md) says which way we cut |
| T105 | TODO | T101, T104 | The storage interface, with local files and OneDrive. The tests use a fake `rclone` | A game in OneDrive can be added and fetched. A fetch that is cut off never leaves a file that looks whole |
| T106 | TODO | T105 | On a full-game run, the fetched copy goes away once every detect chunk is saved | Tests show that it does, and that the user's own files are never removed |
| T107 | DONE | T103 | The game registry: every game, where it is stored, and its place in [the split](evaluation.md#splits). It stays in `data/`, out of git. The games are in `data/incoming/<date>/`. Flexus can't write there, so a normal session runs the command on them afterwards | One command makes the split and saves it, always the same for the same games, and never puts [the games we have used](evidence/README.md#where-the-clips-come-from) or 2026-11-11 in holdout. Commands that tune or train refuse holdout games. [Evidências](evidence/T107.md) |
| T108 | DONE | T102 | `scout clip <game>` cuts a clip for labelling at a constant 30 fps and adds it to `data/`, with its game and start time | The label tool opens it, and its first frame is the one asked for. [Evidências](evidence/T108.md) |
| T109 | DONE | T107, T108 | Choose the moments to label in a game and cut them: one-second bursts in train games, two 15 s clips in tune and holdout games. The choice can't depend on where the detector finds the ball, or the labels would favour easy balls | The same game always gives the same moments, spread over all of it. [Evidências](evidence/T109.md) |
| T110 | DONE | T109 | Run that over the 40 games, straight from the external drive, where they all are. In a normal session, because it writes to `data/` | [The amounts in the roadmap](roadmap.md#m1-data) are cut. [Evidências](evidence/T110.md) |
| T111 | DONE | – | `scout draft <clip>` runs Opus in an empty workspace, with [the command that worked](evidence/2026-12-opus-drafting.md#the-command-that-worked) and a prompt that states [the format](stage-contracts.md#draft-import), then imports the result. It takes several clips, and skips those already drafted | Tests with a fake `claude` cover a good draft, a bad one, and a run that stops partway. [Evidências](evidence/T111.md) |
| T112 | DONE | T111 | A few test drafts on the user's Claude subscription, of clip01, and how much of the limit a clip uses | Evidence says how well the draft matches clip01's labels, and what share of the limit it used. [Evidências](evidence/T112.md) |
| T113 | DONE | T110, T112 | Draft 50 training bursts in batches that fit the limit, and review them: enough for [the first training](decisions/026-first-training-set.md) | Every one of the 50 is reviewed. [Evidências](evidence/2026-12-first-bursts.md) |
| T114 | BLOCKED | T110, T112 | [AGUARDA_HUMANO] Review the holdout clips. All 10 are drafted | Every frame is reviewed, and [the zones](evaluation.md#zones) are named |
| T115 | DONE | – | `scout export` to COCO, for box detectors. Labels hold the ball's centre but not its size, so settle which box to write | clip01 exports, and a COCO reader finds the ball where the labels say. [Evidências](evidence/T115.md) |
| T116 | DONE | T115 | `scout export` to WASB's format | WASB's own reader finds the ball where the labels say. [Evidências](evidence/T116.md) |
| T117 | DONE | – | A speed test for an L4 that takes about 5 minutes: half precision, batching, TensorRT, and whether the GPU waits for frames | It runs on the Mac with what the Mac supports, and writes one table of results. [Evidências](evidence/T117.md) |
| T118 | BLOCKED | T117 | [AGUARDA_HUMANO] Rent an L4, on Colab or serverless, and run the test and `make check` on it | Evidence has the measured speed and cost, in place of [the estimate](evidence/2026-12-gpu-costs.md), and says whether the tests pass on Linux |
| T119 | DONE | T112 | `scout draft` leaves nothing behind: `claude` works, temporary files included, in a folder that is always removed, also when it fails or is stopped. One draft left 2.1 GB in `/tmp`: [what happened](evidence/T112.md) | Tests with the fake `claude` show that its temporary files are gone after a good draft, a refused one and an interrupted one. [Evidências](evidence/T119.md) |
| T120 | DONE | T108 | A clip starts on the frame its id says also in a file whose video starts later than its sound: finding T108/4#R1 in [FINDINGS.md](FINDINGS.md) | A test with a video track that starts 0.1 s late fails before and passes after. [Evidências](evidence/T120.md) |
| T121 | BLOCKED | T113 | [AGUARDA_HUMANO] Draft and review the other 94 training bursts, for [the third training](decisions/030-ball-goal.md). Claude drafts them, with the user's yes for the subscription, and the user reviews | Every burst is reviewed |
| T122 | DONE | T107, T115 | `scout export` refuses clips of tune games too, not only holdout: training labels come [only from train](evaluation.md#splits). Clips whose game isn't in the split, such as clip01, still export | Tests show that a tune clip and a holdout clip are refused in both formats, with nothing written, and that a train clip and clip01 export. [Evidências](evidence/T122.md) |
| T123 | DONE | T111 | `scout label` shows the ball moving: it plays the clip with a few seconds of its game before and after, the draft's mark on top, the clip alone in a loop, and slow motion. One key confirms every frame not reviewed yet as the draft says, hidden and out included. A clip without its game on the disk plays without the seconds around it. Several clips can be opened from one list. A prototype the user has reviewed with is in `data/experiments/2026-12-25-video-review/` | Tests cover the server: the video and where the clip starts in it, a clip whose game is missing, and one key that keeps each frame's own visibility and leaves reviewed frames alone. The evidence says what to try by hand. [Evidências](evidence/T123.md) |
| T124 | DONE | T107, T119, T214, T405 | Fix the defects still open in [FINDINGS.md](FINDINGS.md) that can lose or show something they shouldn't: T107/7#R1, T119/4#R1, T119/4#R3, T214/4#R2 and T405/6#R3. Add the missing tests of T119/4#R2, T120/4#R1 and T217/7#R1 | Each defect has a test that fails before and passes after, or the evidence says how it was checked by hand. FINDINGS.md is up to date. [Evidências](evidence/T124.md) |
| T125 | DONE | T207, T302, T305 | Add the missing tests of the benchmark and of the training that are open in [FINDINGS.md](FINDINGS.md): T305/4#R1, T305/4#R2, T207/5#R1, T207/5#R2, T302/4#R1 and T302/4#R2 | Each test fails with the wrong code its finding describes. No code changes, unless a test shows a defect. [Evidências](evidence/T125.md) |
| T126 | DONE | T124, T301 | Fix T301/6#R2, T124/4#R1 and T124/4#R2, open in [FINDINGS.md](FINDINGS.md) | A second training in one Colab session can't bring back the first one's weights. Two videos of the same name swapped between their games' folders are accepted, or the message says what to do. The evidence of T124 is right. [Evidências](evidence/T126.md) |
| T127 | DONE | T109, T212, T214, T216, T404 | Add the missing tests of events, cuts, corrections and the game split that are open in [FINDINGS.md](FINDINGS.md): T212/5#R1, T404/5#R1, T404/5#R2, T216/4#R1, T216/4#R2, T216/4#R3, T214/4#R1, T214/4#R3, T107/7#R2 and T109/4#R1 | Each test fails with the wrong code its finding describes. No code changes, unless a test shows a defect. [Evidências](evidence/T127.md) |

## M2 Tracking without training

E0 to E2 are in [the table of experiments](roadmap.md#ball-experiments). A change goes in only if it passes [the benchmark's rule](evaluation.md#benchmark-procedure).

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T201 | DONE | T110, T112 | E0: draft and review the tune clips, with hidden frames marked | Every frame is reviewed, and [the zones](evaluation.md#zones) are named. [Evidências](evidence/2026-12-first-bursts.md#the-tune-clips-reviewed) |
| T202 | DONE | – | `scout bench` scores a tracker too, with the share of frames where it says "unavailable" | Today's baseline has a score on clip01, by zone. [Evidências](evidence/T202.md) |
| T203 | DONE | T202 | The offline path search as a function, starting from [the lab's code](evidence/2026-12-ball-experiments.md#the-path-search) and vectorised with NumPy. It can answer "unknown" ([ADR-007b](decisions/007b-offline-ball-tracking.md)) | On clip01's saved candidates its recall is in the lab's range, and long gaps stay open. [Evidências](evidence/T203.md) |
| T204 | DONE | T001, T203 | The `ball` stage uses it. Filled positions are `inferred`, and the stage's version goes up. `scout attacks` uses the same stage with fewer looks per second, so it changes too | On go010934 no goal loses its clip, and a full game's candidates take minutes. [Evidências](evidence/T204.md) |
| T205 | DONE | T204 | E1: motion as a second source of candidates. Its scores can't be compared with the detector's | The benchmark shows what it adds on clip01, by zone, and what the cap costs. [Evidências](evidence/T205.md) |
| T206 | DONE | T201, T205 | Measure E1 on the tune clips, with and without the roof crop. If it wins, change the defaults | Evidence says, by game and zone, whether the gain holds and whether the crop loses high balls. Neither goes in. [Evidências](evidence/T206.md) |
| T207 | DONE | T202 | E2: WASB with its published soccer weights, in the benchmark only. Check the licences of the code and the weights first | clip01 has WASB's candidates next to the detector's. [Evidências](evidence/T207.md) |
| T208 | DONE | T206, T207 | Measure E2 on the tune clips | Evidence says what it finds in the air and far away that E1 misses. Too little to add it. [Evidências](evidence/T208.md) |
| T209 | DEFERRED | T208 | WASB as a source in the `detect` stage, once E2 or E4 shows it is worth it | The `ball` stage uses it like any other source |
| T210 | DONE | – | The linking rule in `tracking/linking.py`, starting from the lab's two `link.py` scripts ([ADR-016](decisions/016-tracklet-linking.md)). When unsure, it doesn't join | Tests cover each reason to join, each reason not to, and a tie. [Evidências](evidence/T210.md) |
| T211 | DONE | T210 | The linking stage and its table. Doubtful joins go to the review queue | It runs on tabela and longer_video, and the overlay shows each player's number beside the tracklet's. [Evidências](evidence/T211.md) |
| T212 | DONE | T211 | Possession and events follow linked players instead of tracklets | A broken track that was joined no longer looks like a pass to oneself. [Evidências](evidence/T212.md) |
| T213 | DONE | T211 | Say who is who on tabela and longer_video | A list says which tracklets are the same person. [Evidências](evidence/T213.md) |
| T214 | DONE | T213 | A command that scores tracking and linking against that list, `labels/players.json`: tracklets per person, wrong joins, and changes of person inside a tracklet. The list belongs to one saved run, so the command also has to score a new run of the same clip, by matching boxes | Evidence has both clips, without anyone's name. [Evidências](evidence/T214.md) |
| T216 | DONE | T214 | Cut a tracklet where the shirt changes colour for good, because it is probably another person from there on: [what we saw](evidence/T213.md). The parts can then be linked like any others | T214's command shows, on both clips, how many changes of person are left and how many cuts were wrong. [Evidências](evidence/T216.md) |
| T217 | DONE | T216 | Fewer wrong joins after the cuts by shirt colour. The user decided on 2026-12-25 that linking must not join the two parts of a cut again. Look too at why a cut makes [other wrong joins](evidence/T216.md#every-cut). Don't fit settings to the two clips | T214's command shows, on both clips, right and wrong joins before and after, and no right cut joined again. [Evidências](evidence/T217.md) |
| T215 | DONE | T206, T208 | Set DP-03, the ball recall that ends M3. The user did, on 2026-12-29 | It is in [an ADR](decisions/030-ball-goal.md), and no longer pending in CLAUDE.md |

## M3 Ball model v1

E3 to E6 are in [the table of experiments](roadmap.md#ball-experiments).

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T301 | DONE | T115, T122 | A Colab notebook that installs this package and trains RF-DETR Small on crops of the pitch, on [the first 50 bursts](decisions/026-first-training-set.md). The images that check the training come from train games too, and from other games than the ones it learns from. The training packages are the `train` group in `pyproject.toml` | A run of a few steps gives weights that `scout bench` loads. [Evidências](evidence/T301.md) |
| T302 | DONE | – | Overlapping tiles as a detector, next to the single full-width pass. [Evidências](evidence/T302.md) | `scout bench` runs both on clip01 |
| T303 | BLOCKED | T113, T215, T301 | [AGUARDA_HUMANO] E3: run the training on Colab, and bring the weights back | The weights are in `models/`, with the settings and clips behind them |
| T304 | TODO | T302, T303 | Measure E3 on the tune clips, after tracking: one pass against tiles. Try motion and the roof crop again with the new weights: [why](evidence/T206.md#other-prices-and-caps) | Evidence has it, by game and zone |
| T305 | DONE | T116, T207 | E4: a Colab notebook that trains WASB on the same clips | A run of a few steps gives weights that `scout bench` loads. [Evidências](evidence/T305.md) |
| T306 | BLOCKED | T113, T305 | [AGUARDA_HUMANO] E4: run the training on Colab, and bring the weights back | The same as for E3 |
| T307 | TODO | T304, T306 | Measure E4 on the tune clips, against E3 | Evidence has it, by game and zone |
| T308 | DEFERRED | T307 | E5: train D-FINE-S | Evidence has it, by game and zone |
| T309 | DEFERRED | T307 | E6: merge the candidates of E3 and E4 | Evidence has it, by game and zone |
| T310 | TODO | T315 | Make the best of the three trainings the default model, with an ADR | clip01 runs from start to finish with it |
| T311 | DONE | – | Score possession, by team and by player, and set the format of its labels | A small example gets the score worked out by hand. [Evidências](evidence/T311.md) |
| T312 | BLOCKED | T114, T311 | [AGUARDA_HUMANO] Label possession on the holdout clips, in [this format](data-model.md#labels) | Every holdout clip has its labels |
| T313 | TODO | T310, T312 | The final score on the holdout games, once: the ball by zone, and possession. The score by player also needs the user's [list of who each tracklet is](data-model.md#labels) in that run | Evidence has it, next to [the goal](decisions/030-ball-goal.md) |
| T314 | BLOCKED | T121, T307 | [AGUARDA_HUMANO] The third training: the better of E3 and E4, on all the reviewed bursts, on Colab. Bring the weights back | The same as for E3 |
| T315 | TODO | T314 | Measure the third training on the tune clips, against E3 and E4 | Evidence has it, by game and zone, next to [the goal](decisions/030-ball-goal.md) |

## M4 Full game

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T401 | TODO | T118 | A GPU container that runs `scout run <game>` | It builds, and `make check` passes inside it |
| T402 | BLOCKED | T106, T310, T401 | [AGUARDA_HUMANO] Rent an L4 and approve the cost. Then run one full game on it, stopped and resumed partway. If that needs shared storage, settle DP-04 first | Evidence has the time and the cost |
| T403 | DONE | T212 | The review queue puts the doubts that matter most first | Each row says why it ranks where it does, and tests cover the order. [Evidências](evidence/T403.md) |
| T404 | DONE | T212 | Corrections to events and teams: their format, and applying them over the tables | A corrected event is `reviewed`, and stays so when the stages run again. [Evidências](evidence/T404.md) |
| T405 | DONE | T403, T404 | A page that plays the seconds behind each doubt and saves the answer, including "I don't know" | A whole queue can be reviewed without opening the full video. [Evidências](evidence/T405.md) |
| T406 | BLOCKED | T402, T405 | [AGUARDA_HUMANO] Review one full game with it, and time that and today's manual method | Evidence has both times (K08) |
| T407 | BLOCKED | T406 | [AGUARDA_HUMANO] Decide [gate D2](risks-and-hypotheses.md#investment-gates) | The decision is in an ADR |
| T408 | DONE | T403 | The review queue doesn't say that no event depends on a short track that linking joined, when one does: finding T403/4#R1 in [FINDINGS.md](FINDINGS.md) | A test with a joined short track that made an event fails before and passes after. [Evidências](evidence/T408.md) |

## M5 Active learning

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T501 | TODO | T313 | The v1 ball model drafts labels in place of Opus | The label tool opens one of its drafts |
| T502 | TODO | T501 | Pick the uncertain frames, so that people review only those | On a reviewed tune clip, the frames it picks hold most of the draft's errors |
| T503 | BLOCKED | T502 | [AGUARDA_HUMANO] Review the uncertain frames of new clips from the train games | Those frames are reviewed |
| T504 | BLOCKED | T503 | [AGUARDA_HUMANO] Train v2 on Colab, and bring the weights back | The weights are in `models/`, with the settings and clips behind them |
| T505 | TODO | T504 | Measure v2 on the tune clips, against v1 | Evidence has it, by game and zone |

## Any time

| ID | State | Depends on | Delivery | Done when |
|---|---|---|---|---|
| T901 | DONE | – | A command that removes old run folders, but never the ones in `latest.json` or `latest-attacks.json` | It lists what it would remove, and removes it only when told to. [Evidências](evidence/T901.md) |
