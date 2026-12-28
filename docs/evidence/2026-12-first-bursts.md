# The first bursts and the tune clips drafted by Claude

**2026-12-25, M1 Mac.** `scout draft` with Opus 5.6 at low effort and the code of commit `4887c2b`, on the second and third burst of 5 train games: 2026-01-21, 04-08, 06-17, 08-12 and 10-28. The drafts are named `opus56`. Twenty more were drafted the same day, and the user reviewed all thirty: [the review](#the-review-of-all-thirty).

**Result:** the user changed 15 of the 900 frames, and moved no position. In the first ten, a frame costs almost 3 times what it did on [clip01](T112.md).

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

## The review of all thirty

30 bursts of 25 train games, 900 frames. The user reviewed them on a page made for this, which plays 6 seconds of video around the burst: still frames weren't enough to tell the ball. The page isn't in the repository yet.

| The draft said | Frames | The user kept it | The user changed it |
|---|---|---|---|
| Visible, with a position | 633 | 633, none moved | 0 |
| Hidden | 109 | 94 | 15, all to visible |
| Out of the image | 158 | 158 | 0 |
| All | 900 | 885 | 15 (1.7%) |

- **The only mistake found is giving up too early:** 14% of the frames marked hidden show the ball. They are in 4 bursts: `2026-01-21-041077` (9), `2026-03-18-102349` (3), `2026-11-04-100775` (2) and `2026-12-02-045460` (1).
- **Six bursts have no ball in any frame:** five are out of the image and one is hidden throughout.
- **The review is quick:** the last 28 bursts were saved within 14 minutes.

## The second batch, and the tune clips

The same day, with the code from after T119. Costs are at list price.

| | Train bursts | Tune clips |
|---|---|---|
| Drafted | 20, of 20 train games | All 10, of 5 tune games |
| Frames | 600 | 4,500 |
| Frames with a position | 498 | 3,898 |
| Price, whole and per 100 frames | $9.30, $1.55 | $15.87, $0.35 |
| Reviewed by the user | All 20 | All 10, by 2026-12-27 |

- **In the 20 bursts the user changed 34 of 600 frames** and moved no position. Four frames marked hidden show the ball. One whole burst, `2026-07-15-048519`, is hidden and not out of the image.
- **In all 50 reviewed bursts,** 49 of 1,500 frames changed (3.3%), none of the 1,131 drafted positions moved, and 1,150 frames show the ball.
- **Nothing was left in `/tmp`** by these thirty drafts, which used the prompt of [T119](T119.md).
- **A long clip costs less per frame** than a burst, and less than clip01 did.
- **Twelve frames of each tune draft were looked at, enlarged.** Most marks are on the ball. In one clip, at frames 0 and 190, no ball could be seen under the mark.

## The tune clips, reviewed

2026-12-27. The user reviewed all 4,500 frames, nine of the ten clips with the page of [T123](T123.md). The ball is visible in 3,991, hidden in 509 and never out of the image.

| The draft said | The review says | Frames |
|---|---|---|
| Hidden | Visible | 91 |
| Out of the image | Hidden | 164 |
| Out of the image | Visible | 9 |
| Visible | Hidden | 7 |
| Visible | Visible, at another place | 7 |
| **Changed** | | **278 (6.2%)** |

- **One clip has 178 of the changes:** its draft says that the ball is out of the image for the last 5 s, and the user says hidden. Two clips have no change.
- **The draft again gives up too early:** 91 of the 429 frames it marked hidden show the ball (21%), 59 of them in one clip.
- **The seven positions moved** are at most 9 px away, inside the 20 px that count as a hit.

### Zones

Claude named [the zones](../evaluation.md#zones) from the reviewed positions and a picture every half second. **The user hasn't checked them.** The borders are off by a few frames at most where the ball leaves the ground, and "middle" and "far sideline" meet at a height in the image, not at a line on the pitch.

| Zone | Frames | Ball visible | Games |
|---|---|---|---|
| Far sideline | 1,410 | 1,277 | 5 |
| Goalmouth | 911 | 807 | 5 |
| Middle | 805 | 765 | 5 |
| Near camera | 772 | 589 | 3 |
| In the air | 602 | 553 | 5 |

## What the rest would use

The fifty bursts cost $22.92 at list, $0.46 a burst. At that price, the 94 train bursts left cost about $43. By the estimate of T112 that is 1.2 limits of 5 hours. The user's own meter, which also counted other work, gives at most 2.7.

The 10 holdout clips were drafted on 2026-12-26 for $14.76 and wait for a review. Two more train bursts were drafted that day, for $0.89.

## Limits

- **The review started from the draft,** and one key accepts a whole burst. An error of a few pixels could go unnoticed, so "none moved" doesn't measure the precision of the positions.
- **The zones of the tune clips** are Claude's, and only a few frames of each clip were looked at to name them.
