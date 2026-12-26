"""Ball labels in the formats that detectors train on. The formats: ADR-011. The box for COCO: ADR-018."""

import csv
import io
import math
from collections import Counter
from collections.abc import Iterable
from typing import NamedTuple

import polars as pl

from scout_amador.core.types import State, Visibility

from .store import LabelMeta

BALL_CATEGORY = {"id": 1, "name": "ball", "supercategory": "none"}

WASB_FILE = "Label.csv"
WASB_COLUMNS = ("file name", "visibility", "x-coordinate", "y-coordinate")


class Coco(NamedTuple):
    content: dict
    #: The frame behind each image's file name.
    images: dict[str, int]
    #: How many labels were not exported, by reason.
    left_out: dict[str, int]


#: Where a visible ball is, in pixels. None: there is no ball to find.
Position = tuple[float, float] | None


class Stretch(NamedTuple):
    """Consecutive frames that a person settled."""

    first: int
    #: The ball in each frame, from the first on.
    balls: list[Position]


class Wasb(NamedTuple):
    #: The text of each stretch's Label.csv, by its path in the folder.
    tables: dict[str, str]
    #: The frame behind each image's path in the folder.
    images: dict[str, int]
    #: How many images have a visible ball.
    balls: int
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


def _settled(labels: pl.DataFrame) -> tuple[list[dict], dict[str, int]]:
    """The rows to export, in frame order, and how many were left out, by reason."""
    rows, left_out = [], Counter()
    for row in labels.sort("frame").iter_rows(named=True):
        has_position = all(v is not None and math.isfinite(v) for v in (row["x"], row["y"]))
        reason = _why_left_out(row, has_position)
        if reason is None:
            rows.append(row)
        else:
            left_out[reason] += 1
    return rows, dict(left_out)


def to_coco(clip: str, labels: pl.DataFrame, meta: LabelMeta, ball_box_px: float) -> Coco:
    """One image per reviewed frame, with a square box centred on the ball if it is visible.

    `ball_box_px` is the side at 1080p. A box over the edge isn't cut: that would move its centre.
    """
    side = ball_box_px * meta.height / 1080
    rows, left_out = _settled(labels)
    images, annotations, frames = [], [], {}
    for row in rows:
        x, y = row["x"], row["y"]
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
    return Coco(content, frames, left_out)


def stretches(labels: pl.DataFrame) -> tuple[list[Stretch], dict[str, int]]:
    """The frames to export, split where one is missing, and how many labels were left out, by reason."""
    rows, left_out = _settled(labels)
    found: list[Stretch] = []
    for row in rows:
        if not found or row["frame"] != found[-1].first + len(found[-1].balls):
            found.append(Stretch(row["frame"], []))
        visible = row["visibility"] == Visibility.VISIBLE
        found[-1].balls.append((row["x"], row["y"]) if visible else None)
    return found, left_out


def wasb_image(i: int) -> str:
    """The name of a folder's image number `i`. WASB's reader sorts names as text, hence the zeros."""
    return f"{i:06d}.jpg"


def wasb_table(balls: Iterable[Position]) -> str:
    """The text of a Label.csv for images numbered from 0."""
    text = io.StringIO()
    table = csv.writer(text, lineterminator="\n")
    table.writerow(WASB_COLUMNS)
    for i, ball in enumerate(balls):
        table.writerow((wasb_image(i), 1, *ball) if ball else (wasb_image(i), 0, "", ""))
    return text.getvalue()


def read_wasb_table(text: str) -> list[Position]:
    """The balls that `wasb_table` wrote. ValueError if it didn't write this text."""
    header, *rows = csv.reader(io.StringIO(text)) if text else [()]
    if tuple(header) != WASB_COLUMNS:
        raise ValueError(f"the columns of a {WASB_FILE} must be {', '.join(WASB_COLUMNS)}")
    balls: list[Position] = []
    for i, (name, visibility, x, y) in enumerate(rows):
        if name != wasb_image(i) or visibility not in ("0", "1"):
            raise ValueError(f"row {i + 1} of a {WASB_FILE} is wrong: {name}, {visibility}")
        ball = (float(x), float(y)) if visibility == "1" else None
        if ball and not all(map(math.isfinite, ball)):
            raise ValueError(f"row {i + 1} of a {WASB_FILE} has no real position")
        balls.append(ball)
    return balls


def to_wasb(clip: str, labels: pl.DataFrame) -> Wasb:
    """The layout of WASB's tennis reader: `<clip>/<first frame>/`, with numbered images and a Label.csv.

    The reader needs frames without gaps, so each stretch of consecutive frames has its own folder,
    numbered from 0.
    """
    found, left_out = stretches(labels)
    tables, images, balls = {}, {}, 0
    for stretch in found:
        folder = f"{clip}/{stretch.first:06d}"
        images.update({f"{folder}/{wasb_image(i)}": stretch.first + i for i in range(len(stretch.balls))})
        balls += sum(ball is not None for ball in stretch.balls)
        tables[f"{folder}/{WASB_FILE}"] = wasb_table(stretch.balls)
    return Wasb(tables, images, balls, left_out)
