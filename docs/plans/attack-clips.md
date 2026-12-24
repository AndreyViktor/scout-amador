# Plan: attack clips

**Status:** steps 1 to 4 are built and work on two clips ([result](../evidence/2026-12-attack-clips.md#the-built-version)). Step 5 has [a first half, with every clip labelled by the user](../evidence/2026-12-attack-clips.md#what-the-clips-show). The command that scores a game against a list is built ([check](../evidence/T001.md)). Step 5 is done: [a full game, scored](../evidence/T003.md), misses the targets. Step 6 is decided: [the ball tracker comes next](../decisions/019-ball-tracker-next.md).

**What the user gets:** after a game, a folder of short clips, one for each time the ball got near a goal, and a list with the times. Whoever logs the goals watches those instead of the whole game. Why this feature comes first: [ADR-013](../decisions/013-first-deliverable.md).

**Why it can start now:** a [first check](../evidence/2026-12-attack-clips.md) found all four known attacks with the untrained detector, looking at the ball five times a second. At that rate a full game fits in an evening on the Mac, so it needs no GPU and no training.

## How it will be used

```bash
scout games add 2026-12-10 ~/Videos/game.mp4
scout mark-goals 2026-12-10      # click the corners of each goal mouth, once per video
scout attacks 2026-12-10         # writes data/games/2026-12-10/attacks/
scout review-clips 2026-12-10    # say what each clip shows
scout score-attacks 2026-12-10 goals.csv   # which goals and shots on a list have a clip
```

The folder holds clips named by time and side, such as `0012_18m40s_left.mp4`, and `attacks.csv`.

## The rule

1. Look at the ball five times a second.
2. Count a sighting when the ball is inside a goal region and isn't too big. The region is the goal mouth only: with the area in front of it there was [far more to watch and no more goals](../evidence/2026-12-attack-clips.md#one-full-half). A big ball is close to the camera, not at the far goal.
3. Join sightings at the same goal that are close in time into one visit. Drop visits with too few sightings.
4. Cut from a few seconds before to a few seconds after. Clips that overlap become one.

Sides are "left" and "right". Naming the attacking team would need the teams and the half-time switch, so it isn't in this version.

## Steps

| # | Build | Done when |
|---|---|---|
| 1 | **Detection at a lower rate.** New setting `detect.every`, default 1. The cache key includes it. The box size of each ball candidate is saved too | On tabela, `every: 6` gives the same boxes as the full run on the frames they share |
| 2 | **The `attacks` stage,** which reads only `ball`, and a way to run just the stages it needs. New settings: goal regions and the rule's numbers | It repeats the first check's result on both clips. Tests cover a missing ball, a big ball, merging, and visits at the start and end of a game |
| 3 | **`scout mark-goals`:** click around each goal on one frame in the browser. Saved in the game's `goals.yaml`, so a hand-written `config.yaml` is never rewritten | Both goals can be marked without editing a file |
| 4 | **The clip cutter and `scout attacks`,** with sound kept | Clips start and end where the list says. Running it again redoes nothing |
| 5 | **One full game, scored** against a list of its goals and shots | We know what was missed, how many clips there are, and how much is left to watch |
| 6 | **Decide with those numbers:** good enough, change the rule, or start on the ball tracker (M2) | The decision is in an ADR |

Steps 1 to 4 can be built and tested on the clips we have. Step 5 needs a full game.

## How we judge it

| Measure | Target |
|---|---|
| Goals that have a clip | 95% or more |
| Shots that have a clip | 80% or more |
| Video left to watch | 25% of the game or less |

The user agreed to these targets on 2026-12-22. Settings are chosen on one or two tune games, and never on holdout games.

If goals are missed, the ball is the problem, and that is work for M2 and M3. If too much is left to watch, the rule is: sort clips by strength of evidence, or ignore a ball that is being fetched.

## Risks

- **The camera moves during a game.** The regions would then be wrong. This version assumes it stays put. We check the first game for it.
- **Low light or a far goal** hides the ball. The first check covers one venue.
- **GoPro splits long recordings,** and a game can be added in several files. A clip can start in one file and end in the next ([check](../evidence/T102.md)). A pause between two files isn't noticed.
- **`every` is only for the ball.** Player tracking needs every frame, so possession and events aren't run at the lower rate.

## Not in this version

Shot or goal detection, team names, a highlights reel with music, sharing outside the group, and the OneDrive adapter. The first game is copied by hand.
