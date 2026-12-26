"""Where to cut the training crops out of the labelled frames, and the ball's box in each (ADR-027)."""

import math
import random
from typing import NamedTuple

from scout_amador.core.config import TrainingConfig
from scout_amador.core.errors import ScoutError

from .export import Coco

#: The area around a label that no crop's edge may cross, in sides of its box. Every box has one size, so a
#: ball near the camera is larger than its box. A piece of it in a crop without a box would count as no ball.
CLEAR = 2.0


class Crop(NamedTuple):
    file_name: str
    #: The frame it is cut from, its top left corner there, and its side, in pixels.
    frame: int
    x: int
    y: int
    side: int
    #: x, y, width and height of the ball's box in the crop, as COCO has it. None: the crop has no ball.
    ball: list[float] | None


def choose_crops(clip: str, coco: Coco, c: TrainingConfig) -> list[Crop]:
    """`c.crops` squares in each frame whose number divides by `c.every`, always the same ones.

    If the frame has a ball, the first holds it. The others are anywhere. The ball's box isn't cut at the
    image's edge, as in `to_coco`.
    """
    boxes = {a["image_id"]: a["bbox"] for a in coco.content["annotations"]}
    crops = []
    for image in coco.content["images"]:
        frame = coco.images[image["file_name"]]
        if frame % c.every:
            continue
        width, height = image["width"], image["height"]
        side = min(round(c.crop_px * height / 1080), width, height)
        box = boxes.get(image["id"])
        spans = _clear_spans(box, width, height) if box else None
        if spans and side < max(math.ceil(b) - math.floor(a) for a, b in spans):
            raise ScoutError(f"training.crop_px is {c.crop_px}, too small to hold a ball with room around it")
        for i in range(c.crops):
            x, y = _place(random.Random(f"{clip}-{frame}-{i}-{c.seed}"), spans, i == 0, width, height, side)
            inside = spans and all(_holds(at, side, span) for at, span in zip((x, y), spans, strict=True))
            ball = [box[0] - x, box[1] - y, box[2], box[3]] if inside else None
            crops.append(Crop(f"{clip}-{frame}-{i}.jpg", frame, x, y, side, ball))
    return crops


Span = tuple[float, float]


def _clear_spans(box: list[float], width: int, height: int) -> tuple[Span, Span]:
    """The part of the image to keep whole around a box, from left to right and from top to bottom."""

    def span(start: float, size: float, end: int) -> Span:
        middle, half = start + size / 2, size * CLEAR / 2
        return max(0.0, middle - half), min(float(end), middle + half)

    return span(box[0], box[2], width), span(box[1], box[3], height)


def _holds(at: int, side: int, span: Span) -> bool:
    return at <= span[0] and span[1] <= at + side


def _touches(at: int, side: int, span: Span) -> bool:
    return at < span[1] and span[0] < at + side


def _place(
    rng: random.Random, spans: tuple[Span, Span] | None, with_ball: bool, width: int, height: int, side: int
) -> tuple[int, int]:
    """The top left corner of a crop that holds the whole ball or none of it."""
    if spans and with_ball:
        return tuple(
            rng.randint(max(0, math.ceil(b) - side), min(end - side, math.floor(a)))
            for (a, b), end in zip(spans, (width, height), strict=True)
        )
    while True:  # ends: the places that hold the ball are among those drawn
        at = rng.randint(0, width - side), rng.randint(0, height - side)
        if not spans:
            return at
        both = list(zip(at, spans, strict=True))
        if all(_holds(p, side, s) for p, s in both) or not all(_touches(p, side, s) for p, s in both):
            return at
