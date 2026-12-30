# Product requirements

> If this file conflicts with your judgment, this file wins. Flag the conflict; don't override it silently.

## Vision

Turn an ordinary recording of an amateur football match into individual performance data that people can check, and use the history to help build balanced teams.

The point is not to replace a spreadsheet of goals. Someone in the group already watches the video and logs goals, plays and the score in Excel. Repeating that without a real gain isn't enough.

**Positioning:** scouting for amateur football. Not refereeing, and not professional assessment.
**Stage:** finding out whether it works. We have one user's group and its recordings.

## Who it is for

| User | Needs | Gets |
|---|---|---|
| Organiser | Register players, process a game, settle doubts, split teams | Less time on analysis, fairer teams |
| Player | Understand their style and see progress | Statistics in context, a profile, their own clips |
| Partner venue | Offer analysis as an extra service | A better experience, possible income |
| Operator | Control cost, incidents and privacy | Traceable processing |

## How games are filmed

- One GoPro near the centre of the sideline, raised above the players, wide angle, with almost the whole pitch in view.
- The camera and the venue can change between games. Nothing may depend on one fixed view.
- Teams wear visible colours, often as bibs, and the colours change from game to game. Goalkeepers often wear no bib.
- We never assume shirt numbers, and never use face recognition.
- **Footage we have:** 40 full games in 1080p, stored in OneDrive.

## Scope

**Now: the engine.** A command-line pipeline that turns a video into tables: players, teams, ball, possession, candidate events, and a queue of moments to check. One person runs it.

**First feature: attack clips.** A short clip each time the ball gets near a goal, so that whoever logs the goals doesn't have to watch the whole game: [the plan](plans/attack-clips.md).

**Later: the app.** Upload, review, player pages, clips, team suggestions. We don't build it until the engine passes gate D2 in [risks-and-hypotheses.md](risks-and-hypotheses.md#investment-gates).

## Principles

1. **Never turn lost tracking into a certain identity.** Unknown stretches stay unknown, and what depends on them inherits the doubt.
2. **Separate detected, inferred, reviewed and unavailable** in every record.
3. **"There was a pass" and "player X made it" are two facts**, each with its own confidence.
4. **Don't invent the ball.** A gap is not a confirmed touch.
5. **Every important number opens the exact seconds of video behind it**, with the model version and review state.
6. **People review exceptions, not whole games.** The queue puts the doubts that matter most first, and "I don't know" is always an answer.
7. **Corrections are kept**, with what changed and when.
8. **No single "good or bad" score.** Show facets of play, the sample size and the uncertainty.
9. **If a player's team can't be told, they are "uncertain".**

## Requirements

| ID | Requirement | Phase | Accepted when | State |
|---|---|---|---|---|
| RF-01 | Take in videos, check them and process them asynchronously | MVP | A video goes in, is versioned, and returns a result and status | Local files only |
| RF-02 | Calibrate each video; a venue profile is a suggestion, never required | POC/MVP | The 2D projection holds for different camera positions | Not started. Needed for distance and heatmaps |
| RF-03 | Detect players, sort them by team and follow them | POC | Tracks can be reviewed, with gaps shown | Prototype |
| RF-04 | Detect and follow the ball; suggest events (possession, passes, shots) | POC | Events have a video excerpt and a confidence | Prototype, no shots. The ball is the weak point |
| RF-05 | A queue of doubts to confirm or correct, with a trail | POC/MVP | A user corrects events without rewatching the game | The queue exists, with the doubts that could change the most events first, and every run applies corrections to events and teams. `scout review` plays each doubt and saves the answer, including "I don't know". Answers about tracks and stretches without the ball aren't applied yet |
| RF-06 | Statistics per player with origin, sample and confidence | MVP | The view separates observed, inferred and confirmed | Not started |
| RF-07 | Clips by play, player and game, with controlled sharing | MVP | Clips export from timestamps | Attack clips built, and tried on [one half of a game](evidence/2026-12-attack-clips.md#one-full-half) |
| RF-08 | Attack and defence profile over time, without an absolute label | V1 | Comparisons adjust for time, position and context | Not started |
| RF-09 | Suggested balanced teams, with manual changes | V1 | Several suggestions, constraints, and an explanation | Not started |
| RF-10 | Link to a partner venue's camera and schedule | V2 | Works by time slot, with participants' permission | Not started |

**Also required**
- Private by default: only the group has access. Participants are told, and sharing, retention and deletion are controlled.
- Large uploads can resume, and processing is queued. Cost per game is visible.
- Quality is recorded by venue, camera, resolution and model. Limits are never hidden.
- Teams can change and players can be substituted during a game.

## Statistics we have in mind

| Group | Candidates | Note |
|---|---|---|
| Basic | Minutes played, team, estimated position, zones, distance | Distance needs calibration |
| Attack | Passes tried and completed, shots, goals, assists | Confirmed only with clear rules and enough confidence |
| Defence | Interceptions, recoveries, tackles, pressure | Hard to tell apart; start with the robust ones |
| Team | Attack and defence strength, line-ups, head-to-head history | Adjust for time, role, opponents and sample size |

## Success metrics

The targets are hypotheses to test, not promises. Definitions are in [evaluation.md](evaluation.md); results are in [evidence/](evidence/README.md).

| ID | What | How | Target | Now |
|---|---|---|---|---|
| K01 | Calibration | Time to set up a new video | 5 minutes or less | Not started |
| K02 | Players | Precision and recall by zone | Report every zone | Not measured |
| K03 | Identity | IDF1 or HOTA, ID switches per minute | 80% of visible time assigned to a player after corrections | Not measured |
| K04 | Ball | Precision and recall by zone, with gaps shown | [The goal for M3](decisions/030-ball-goal.md) | [Baseline, stock model](evidence/2026-12-detector-benchmark.md) |
| K05 | Passes | Precision, for the event and for its author | 80% or more | Not measured |
| K06 | Passes | Recall, for the event and for its author | 65% or more | Not measured |
| K07 | Shots | Precision and recall | Set after a baseline | Not measured |
| K08 | Review | Minutes of human work per 60 minutes of video | Half the manual work or less | No manual baseline yet |
| K09 | New venues | Loss of quality on an unseen venue or camera | Explained and contained | Not measured |
| K10 | Cost | Total cost per hour of video | Known, by scenario | [Estimate](evidence/2026-12-gpu-costs.md) |

## Out of scope

- Professional assessment, official refereeing, or a promise to read every play correctly.
- Live analysis, VAR, body sensors, or requiring several cameras.
- Installing hardware, billing venues, or a marketplace before the engine is proven.

## Open questions

- What counts as a completed pass, a tackle, a recovery or an assist in this format? Labels need one answer.
- Which statistics do players care about for balancing teams, besides goals and preferred position?
- Who may publish clips and statistics, and how long is footage kept? See DP-01 in [CLAUDE.md](../CLAUDE.md).
- How much do venue, pitch size, player count and substitutions vary across the 40 games?
- Who pays first: the organiser, the group or the venue?
