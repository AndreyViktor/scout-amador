"""Score ball candidates against reviewed labels. Definitions: docs/evaluation.md."""

import math
from collections.abc import Sequence
from typing import Protocol

import polars as pl

from scout_amador.core.types import Visibility

THRESHOLDS = [0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5]

Ball = tuple[float, float, float]


class ZoneLike(Protocol):
    name: str
    start_s: float
    end_s: float


def _by_frame(candidates: pl.DataFrame) -> dict[int, list[Ball]]:
    out: dict[int, list[Ball]] = {}
    for f, x, y, s in candidates.select("frame", "x", "y", "score").iter_rows():
        out.setdefault(f, []).append((x, y, s))
    return out


def _top(balls: list[Ball], threshold: float) -> Ball | None:
    return max((b for b in balls if b[2] >= threshold), key=lambda b: b[2], default=None)


def _visible(labels: pl.DataFrame) -> dict[int, tuple[float, float]]:
    seen = labels.filter(pl.col("visibility") == Visibility.VISIBLE.value, pl.col("x").is_not_null())
    return {f: (x, y) for f, x, y in seen.select("frame", "x", "y").iter_rows()}


def reachable(candidates: pl.DataFrame, labels: pl.DataFrame, hit_px: float) -> float:
    """Share of visible balls with any candidate on them: the most a perfect tracker could find."""
    truth, found = _visible(labels), _by_frame(candidates)
    hits = sum(any(math.dist(b[:2], p) <= hit_px for b in found.get(f, [])) for f, p in truth.items())
    return hits / max(len(truth), 1)


def score_top(
    candidates: pl.DataFrame, labels: pl.DataFrame, hit_px: float, fps: float, zones: Sequence[ZoneLike] = ()
) -> dict:
    """Recall and precision of the strongest candidate per frame, at each threshold and per zone."""
    truth, found = _visible(labels), _by_frame(candidates)
    rows = []
    for t in THRESHOLDS:
        hits = false = 0
        for f, balls in found.items():
            ball = _top(balls, t)
            if ball is None:
                continue
            if f in truth and math.dist(ball[:2], truth[f]) <= hit_px:
                hits += 1
            else:
                false += 1
        recall, precision = hits / max(len(truth), 1), hits / max(hits + false, 1)
        f1 = 2 * recall * precision / max(recall + precision, 1e-9)
        rows.append({"score": t, "tp": hits, "fp": false, "recall": recall, "precision": precision, "f1": f1})
    best = max(rows, key=lambda r: (r["f1"], r["recall"]))
    by_zone = []
    for z in zones:
        frames = [f for f in truth if z.start_s <= f / fps < z.end_s]
        balls = {f: _top(found.get(f, []), best["score"]) for f in frames}
        hits = sum(b is not None and math.dist(b[:2], truth[f]) <= hit_px for f, b in balls.items())
        by_zone.append({"zone": z.name, "frames": len(frames), "recall": hits / max(len(frames), 1)})
    return {
        "labelled_visible_frames": len(truth),
        "best": best,
        "thresholds": rows,
        "reachable": reachable(candidates, labels, hit_px),
        "zones": by_zone,
    }
