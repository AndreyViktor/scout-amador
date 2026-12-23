"""Moments a person should check: weak events, broken tracks, and stretches without the ball."""

import math

import polars as pl

from scout_amador.core.config import ReviewConfig
from scout_amador.core.schemas import table


def _item(kind: str, start: float, reason: str, tracklets: str = "", end: float | None = None) -> dict:
    return {
        "time_s": start,
        "end_s": start if end is None else end,
        "kind": kind,
        "reason": reason,
        "tracklets": tracklets,
    }


def weak_events(events: pl.DataFrame) -> list[dict]:
    return [
        _item(
            "event",
            e["time_s"],
            f"{e['type']} with low confidence ({e['flags'] or 'weak evidence'})",
            f"{e['from_tracklet']}->{e['to_tracklet']}",
            e["time_s"] + e["gap_s"],
        )
        for e in events.filter(pl.col("confidence") == "low").iter_rows(named=True)
    ]


def track_problems(tracklets: pl.DataFrame, begin_s: float, c: ReviewConfig) -> list[dict]:
    """Tracks that are very short, and tracks that start where another just ended.

    begin_s is when the video starts: tracks that start right then are not replacements.
    """
    if tracklets.is_empty():
        return []
    ordered = tracklets.sort("frame").with_columns(h=pl.col("y2") - pl.col("y1"))
    columns = ["time_s", "foot_x", "foot_y", "h"]
    ends = (
        ordered.group_by("tracklet_id")
        .agg(
            *[pl.col(k).first().alias(f"first_{k}") for k in columns],
            *[pl.col(k).last().alias(f"last_{k}") for k in columns],
        )
        .sort("first_time_s", "tracklet_id")
        .to_dicts()
    )
    items = [
        _item(
            "short_track",
            t["first_time_s"],
            f"track #{t['tracklet_id']} is shorter than {c.short_track_s:g} s: "
            "noise, occlusion or broken identity",
            str(t["tracklet_id"]),
            t["last_time_s"],
        )
        for t in ends
        if t["last_time_s"] - t["first_time_s"] < c.short_track_s
    ]
    for new in ends:
        start = new["first_time_s"]
        if start - begin_s < c.switch_grace_s:
            continue
        for old in ends:
            if old["first_time_s"] > start:
                break  # sorted by start: no later track can have ended before this one began
            if old is new or not 0 <= start - old["last_time_s"] <= c.switch_max_gap_s:
                continue
            away = math.dist(
                (new["first_foot_x"], new["first_foot_y"]), (old["last_foot_x"], old["last_foot_y"])
            )
            if away < c.switch_max_distance * max(old["last_h"], new["first_h"]):
                a, b = old["tracklet_id"], new["tracklet_id"]
                reason = f"track #{a} ended and #{b} started nearby: probably the same player"
                items.append(_item("id_switch", start, reason, f"{a}->{b}"))
                break
    return items


def ball_gaps(ball: pl.DataFrame, c: ReviewConfig) -> list[dict]:
    """Long stretches with no ball position. A chance can hide in one."""
    gaps = (
        ball.sort("frame")
        .with_columns(lost=pl.col("x").is_null())
        .with_columns(run=pl.col("lost").rle_id())
        .filter("lost")
        .group_by("run", maintain_order=True)
        .agg(start=pl.col("time_s").first(), end=pl.col("time_s").last())
        .filter(pl.col("end") - pl.col("start") >= c.ball_gap_s)
    )
    return [
        _item("ball_gap", s, f"ball not seen for {e - s:.1f} s", end=e)
        for s, e in gaps.select("start", "end").iter_rows()
    ]


def review_queue(
    events: pl.DataFrame, tracklets: pl.DataFrame, ball: pl.DataFrame, c: ReviewConfig
) -> pl.DataFrame:
    begin_s = ball["time_s"].min() or 0.0  # the ball table has a row for every frame
    items = weak_events(events) + track_problems(tracklets, begin_s, c) + ball_gaps(ball, c)
    return table("review_queue", items).sort("time_s", maintain_order=True)
