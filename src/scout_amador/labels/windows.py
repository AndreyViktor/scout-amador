"""Which 3 frames in a row, and which window of them, go in each of WASB's training samples (ADR-029)."""

import math
import random
from typing import NamedTuple

from scout_amador.core.config import TrainingConfig

from .export import Position, Stretch

#: How many frames WASB takes at a time.
FRAMES = 3
#: Width and height of the network's input. Windows have this shape.
SHAPE = (16, 9)


class Window(NamedTuple):
    #: Its name in the clip: the first frame and the window's number.
    name: str
    #: The first of the frames it is cut from, its top left corner there, and its size, in pixels.
    first: int
    x: int
    y: int
    width: int
    height: int
    #: The ball in each frame, in pixels of the window. None: no visible ball with its centre inside.
    balls: list[Position]


def choose_windows(
    clip: str, stretches: list[Stretch], width: int, height: int, window_px: int, c: TrainingConfig
) -> list[Window]:
    """`c.crops` windows on 3 frames in a row, from each that `c.every` divides. Always the same ones.

    The 3 frames are cut at one place. If any has a ball, the first window holds the one nearest to the middle
    frame. The other windows are anywhere. `window_px` is their width at 1080p.
    """
    wide = min(round(window_px * height / 1080), width)
    tall = round(wide * SHAPE[1] / SHAPE[0])
    chosen = []
    for stretch in stretches:
        for start in range(len(stretch.balls) - FRAMES + 1):
            first = stretch.first + start
            if first % c.every:
                continue
            balls = stretch.balls[start : start + FRAMES]
            ball = balls[1] or balls[0] or balls[2]
            for i in range(c.crops):
                rng = random.Random(f"{clip}-{first}-{i}-{c.seed}")
                hold = ball if i == 0 and ball else (None, None)
                x, y = _start(rng, hold[0], width, wide), _start(rng, hold[1], height, tall)
                inside = [_inside(b, x, y, wide, tall) for b in balls]
                chosen.append(Window(f"{first:06d}-{i}", first, x, y, wide, tall, inside))
    return chosen


def _start(rng: random.Random, hold: float | None, length: int, size: int) -> int:
    """Where a window starts along one side of the image, so that it holds the pixel at `hold`, if given."""
    if hold is None:
        return rng.randint(0, length - size)
    pixel = min(math.floor(hold), length - 1)  # a label may be on the image's very edge
    return rng.randint(max(0, pixel - size + 1), min(length - size, pixel))


def _inside(ball: Position, x: int, y: int, width: int, height: int) -> Position:
    if ball is None or not (x <= ball[0] < x + width and y <= ball[1] < y + height):
        return None
    return ball[0] - x, ball[1] - y
