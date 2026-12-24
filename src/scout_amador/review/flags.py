"""Moments a person should check: weak events, broken tracks, and stretches without the ball."""

import polars as pl

from scout_amador.core.config import ReviewConfig
from scout_amador.core.schemas import table

#: Why linking didn't join two tracks, for each reason in the link_doubts table.
LINK_DOUBTS = {
    "tie": "another track fits about as well",
    "no_colour": "one of them has no shirt colour to compare",
    "teams": "joining them would put two teams in one player",
}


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


def short_tracks(tracklets: pl.DataFrame, c: ReviewConfig) -> list[dict]:
    times = (
        tracklets.group_by("tracklet_id")
        .agg(start=pl.col("time_s").min(), end=pl.col("time_s").max())
        .filter(pl.col("end") - pl.col("start") < c.short_track_s)
        .sort("start", "tracklet_id")
    )
    return [
        _item(
            "short_track",
            start,
            f"track #{t} is shorter than {c.short_track_s:g} s: noise, occlusion or broken identity",
            str(t),
            end,
        )
        for t, start, end in times.iter_rows()
    ]


def unsure_links(doubts: pl.DataFrame) -> list[dict]:
    """Pairs of tracks that may be one player, but that linking didn't join."""
    return [
        _item(
            "id_switch",
            d["start_s"],
            f"track #{d['from_tracklet']} ended and #{d['to_tracklet']} started nearby: "
            f"maybe the same player, but {LINK_DOUBTS[d['reason']]}",
            f"{d['from_tracklet']}->{d['to_tracklet']}",
            d["end_s"],
        )
        for d in doubts.iter_rows(named=True)
    ]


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
    events: pl.DataFrame, tracklets: pl.DataFrame, doubts: pl.DataFrame, ball: pl.DataFrame, c: ReviewConfig
) -> pl.DataFrame:
    items = weak_events(events) + short_tracks(tracklets, c) + unsure_links(doubts) + ball_gaps(ball, c)
    return table("review_queue", items).sort("time_s", maintain_order=True)
