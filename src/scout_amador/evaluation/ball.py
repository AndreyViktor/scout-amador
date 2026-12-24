"""Score ball candidates and ball tables against reviewed labels. Definitions: docs/evaluation.md."""

import math
from collections.abc import Mapping, Sequence
from typing import Protocol

import polars as pl

from scout_amador.core.types import State, Visibility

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


def _count(
    balls: Mapping[int, Sequence[float]], truth: Mapping[int, tuple[float, float]], hit_px: float
) -> tuple[int, int]:
    """Right and wrong among the balls reported, one per frame. A frame without a visible ball is wrong."""
    hits = sum(f in truth and math.dist(b[:2], truth[f]) <= hit_px for f, b in balls.items())
    return hits, len(balls) - hits


def _on_ball(candidates: pl.DataFrame, labels: pl.DataFrame, hit_px: float) -> dict[int, bool]:
    """For each frame with a visible ball: whether any candidate is on it."""
    found = _by_frame(candidates)
    return {
        f: any(math.dist(b[:2], p) <= hit_px for b in found.get(f, [])) for f, p in _visible(labels).items()
    }


def reachable(candidates: pl.DataFrame, labels: pl.DataFrame, hit_px: float) -> float:
    """Share of visible balls with any candidate on them: the most a perfect tracker could find."""
    on_ball = _on_ball(candidates, labels, hit_px)
    return sum(on_ball.values()) / max(len(on_ball), 1)


def reachable_by_zone(
    candidates: pl.DataFrame, labels: pl.DataFrame, hit_px: float, fps: float, zones: Sequence[ZoneLike] = ()
) -> dict:
    """The reachable share, overall and per zone."""
    on_ball = _on_ball(candidates, labels, hit_px)
    by_zone = []
    for z in zones:
        hits = [hit for f, hit in on_ball.items() if z.start_s <= f / fps < z.end_s]
        by_zone.append({"zone": z.name, "frames": len(hits), "reachable": sum(hits) / max(len(hits), 1)})
    return {"reachable": sum(on_ball.values()) / max(len(on_ball), 1), "zones": by_zone}


def score_top(
    candidates: pl.DataFrame, labels: pl.DataFrame, hit_px: float, fps: float, zones: Sequence[ZoneLike] = ()
) -> dict:
    """Recall and precision of the strongest candidate per frame, at each threshold and per zone."""
    truth, found = _visible(labels), _by_frame(candidates)
    rows = []
    for t in THRESHOLDS:
        top = {f: ball for f, balls in found.items() if (ball := _top(balls, t)) is not None}
        hits, false = _count(top, truth, hit_px)
        recall, precision = hits / max(len(truth), 1), hits / max(hits + false, 1)
        f1 = 2 * recall * precision / max(recall + precision, 1e-9)
        rows.append({"score": t, "tp": hits, "fp": false, "recall": recall, "precision": precision, "f1": f1})
    best = max(rows, key=lambda r: (r["f1"], r["recall"]))
    by_zone = []
    for z in zones:
        frames = [f for f in truth if z.start_s <= f / fps < z.end_s]
        top = {f: b for f in frames if (b := _top(found.get(f, []), best["score"])) is not None}
        hits, _ = _count(top, truth, hit_px)
        by_zone.append({"zone": z.name, "frames": len(frames), "recall": hits / max(len(frames), 1)})
    return {
        "labelled_visible_frames": len(truth),
        "best": best,
        "thresholds": rows,
        "reachable": reachable(candidates, labels, hit_px),
        "zones": by_zone,
    }


def score_tracker(
    ball: pl.DataFrame, labels: pl.DataFrame, hit_px: float, fps: float, zones: Sequence[ZoneLike] = ()
) -> dict:
    """Recall, precision and share of "unavailable" frames of a `ball` table, overall and per zone."""
    truth = _visible(labels)
    table = {f: (state, (x, y)) for f, state, x, y in ball.select("frame", "state", "x", "y").iter_rows()}

    def score(start_s: float = -math.inf, end_s: float = math.inf) -> dict:
        def within(f: int) -> bool:
            return start_s <= f / fps < end_s

        visible = {f: at for f, at in truth.items() if within(f)}
        rows = {f: row for f, row in table.items() if within(f)}
        reported = {f: at for f, (state, at) in rows.items() if state != State.UNAVAILABLE.value}
        hits, false = _count(reported, visible, hit_px)
        return {
            "frames": len(visible),
            "tp": hits,
            "fp": false,
            "recall": hits / max(len(visible), 1),
            "precision": hits / max(hits + false, 1),
            "unavailable": (len(rows) - len(reported)) / max(len(rows), 1),
        }

    return score() | {"zones": [{"zone": z.name, **score(z.start_s, z.end_s)} for z in zones]}
