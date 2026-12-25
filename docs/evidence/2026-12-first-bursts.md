# The first ten one-second bursts drafted by Claude

**2026-12-25, M1 Mac.** `scout draft` with Opus 5.6 at low effort and the code of commit `4887c2b`, on the second and third burst of 5 train games: 2026-01-21, 04-08, 06-17, 08-12 and 10-28. The drafts are named `opus56`. **The user hasn't reviewed them yet.**

**Result:** the positions look right where they were checked. A frame costs almost 3 times what it did on [clip01](T112.md).

| | Ten bursts | clip01 |
|---|---|---|
| Frames | 300 | 247 |
| Frames with a position | 183 | 232 |
| Price at list, whole and per 100 frames | $4.91, $1.64 | $1.46, $0.59 |
| Time | 470 s | 226 s |
| Share of a 5-hour limit, estimated as in T112 | 13% | Less than 4% |

- **Seven drafts have positions.** Six frames of each were looked at, enlarged. In six drafts the mark is on the ball. In `2026-08-12-072533` it is on a spot of 3 to 5 px, by the far wall, which moves 15 px in the second and isn't in the other bursts of that game that were compared: probably the ball.
- **Three drafts say the ball is out of the image in every frame:** `2026-04-08-040499`, `2026-06-17-042942` and `2026-08-12-043513`. Claude says it can't tell "out" from "hidden" there. One or two frames of each were looked at, and no ball was seen.
- **Four frames show part of a ball marked "out"** (`2026-10-28-073660`, 4 to 7), because its centre is below the image.
- **Nothing was left in `/tmp`,** though this code is from before [T119](T119.md).

## What the rest would use

An estimate, with the price per frame above: the 134 train bursts left, $66 at list, or 1.8 limits of 5 hours, and about 1 h 45 min one at a time. The 9,000 tune and holdout frames, if they cost what clip01 did: $53, or 1.4 limits. Their clips are longer than clip01, so this has to be measured.

## Limits

- **No labels to compare with.** Looking at six frames of a draft isn't a review.
- **Five games,** all indoors at one venue.
