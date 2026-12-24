"""Ball labels in the formats that detectors train on. Which box is written, and why: ADR-018."""

import math
from collections import Counter
from typing import NamedTuple

import polars as pl

from scout_amador.core.types import State, Visibility

from .store import LabelMeta

BALL_CATEGORY = {"id": 1, "name": "ball", "supercategory": "none"}


class Coco(NamedTuple):
    content: dict
    #: The frame behind each image's file name.
    images: dict[str, int]
    #: How many labels were not exported, by reason.
    left_out: dict[str, int]


def _why_left_out(row: dict, has_position: bool) -> str | None:
    """A frame without a box says there is no ball, so only what a person settled may be exported."""
    if row["state"] != State.REVIEWED:
        return "not reviewed"
    if row["visibility"] == Visibility.UNKNOWN:
        return "visibility unknown"
    if row["visibility"] == Visibility.VISIBLE and not has_position:
        return "visible without a position"
    return None


def to_coco(clip: str, labels: pl.DataFrame, meta: LabelMeta, ball_box_px: float) -> Coco:
    """One image per reviewed frame, with a square box centred on the ball if it is visible.

    `ball_box_px` is the side at 1080p. A box over the edge isn't cut: that would move its centre.
    """
    side = ball_box_px * meta.height / 1080
    images, annotations, frames, left_out = [], [], {}, Counter()
    for row in labels.sort("frame").iter_rows(named=True):
        x, y = row["x"], row["y"]
        has_position = all(v is not None and math.isfinite(v) for v in (x, y))
        reason = _why_left_out(row, has_position)
        if reason is not None:
            left_out[reason] += 1
            continue
        name, image_id = f"{clip}-{row['frame']}.jpg", len(images) + 1
        frames[name] = row["frame"]
        images.append({"id": image_id, "file_name": name, "width": meta.width, "height": meta.height})
        if row["visibility"] == Visibility.VISIBLE:
            annotations.append(
                {
                    "id": len(annotations) + 1,
                    "image_id": image_id,
                    "category_id": BALL_CATEGORY["id"],
                    "bbox": [x - side / 2, y - side / 2, side, side],
                    "area": side * side,
                    "iscrowd": 0,
                }
            )
    content = {"images": images, "annotations": annotations, "categories": [BALL_CATEGORY]}
    return Coco(content, frames, dict(left_out))
