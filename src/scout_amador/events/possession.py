"""Who has the ball: the player whose feet are nearest to it."""

import math

import numpy as np
import polars as pl

from scout_amador.core.config import PossessionConfig
from scout_amador.core.schemas import conform, table
from scout_amador.core.types import UNCERTAIN, State


def possession_by_frame(tracklets: pl.DataFrame, ball: pl.DataFrame, c: PossessionConfig) -> pl.DataFrame:
    """One row per frame: the tracklet with the ball (or null), and whether the ball was seen.

    Only a detected ball counts. An inferred position is a guess, so it gives nobody the ball.
    """
    detected = pl.col("state").eq_missing(State.DETECTED.value)
    seen = ball.filter(detected).select("frame", bx="x", by="y")
    height = (pl.col("y2") - pl.col("y1")).clip(lower_bound=1.0)
    dx, dy = pl.col("bx") - pl.col("foot_x"), pl.col("by") - pl.col("foot_y")
    in_box = pl.col("bx").is_between(pl.col("x1"), pl.col("x2")) & pl.col("by").is_between(
        pl.col("y1"), pl.col("y2")
    )
    nearest = (
        tracklets.join(seen, on="frame", how="inner")
        .with_columns(d=(dx**2 + dy**2).sqrt() / height)
        .with_columns(
            d=pl.when(in_box).then(pl.min_horizontal("d", pl.lit(c.in_box_distance))).otherwise("d")
        )
        .filter(pl.col("d") <= c.max_distance)
        .sort("frame", "d", "tracklet_id")
        .group_by("frame", maintain_order=True)
        .first()
        .select("frame", "tracklet_id")
    )
    out = ball.select("frame", "time_s", ball_visible=detected)
    return conform("possession_frames", out.join(nearest, on="frame", how="left", maintain_order="left"))


def possession_segments(
    by_frame: pl.DataFrame,
    player_of: dict[int, int],
    team_of: dict[int, str],
    fps: float,
    c: PossessionConfig,
) -> pl.DataFrame:
    """Join frames into stretches of possession by one player, dropping stretches too short to trust.

    `player_of` and `team_of` go by tracklet. Linking never puts two known teams in one player.
    """
    team_of_player = {player_of[t]: team for t, team in team_of.items() if team != UNCERTAIN}
    raw: list[dict] = []
    held = by_frame.filter(pl.col("tracklet_id").is_not_null())
    for t, tracklet in held.select("time_s", "tracklet_id").iter_rows():
        player = player_of[tracklet]
        if raw and raw[-1]["player_id"] == player and t - raw[-1]["end_s"] <= c.gap_tolerance_s:
            raw[-1]["end_s"] = t
            raw[-1]["frames"] += 1
        else:
            raw.append({"player_id": player, "start_s": t, "end_s": t, "frames": 1})

    min_frames = max(2, math.ceil(c.min_segment_s * fps))
    joined: list[dict] = []
    for s in raw:
        if s["frames"] < min_frames:
            continue
        last = joined[-1] if joined else None
        if last and last["player_id"] == s["player_id"] and s["start_s"] - last["end_s"] <= c.merge_gap_s:
            last["end_s"] = s["end_s"]
            last["frames"] += s["frames"]
        else:
            joined.append(s)
    for s in joined:
        s["team"] = team_of_player.get(s["player_id"], UNCERTAIN)
        s["state"] = State.INFERRED.value
    return table("possessions", joined)


class BallVisibility:
    """Share of frames with the ball seen between two moments, without rescanning the game."""

    def __init__(self, by_frame: pl.DataFrame):
        self._times = by_frame["time_s"].to_numpy()
        self._seen = np.concatenate([[0], np.cumsum(by_frame["ball_visible"].to_numpy())])

    def between(self, start_s: float, end_s: float) -> float:
        """Both ends excluded. With no frame in between, nothing was missed: 1.0."""
        a = int(np.searchsorted(self._times, start_s, "right"))
        b = int(np.searchsorted(self._times, end_s, "left"))
        return float(self._seen[b] - self._seen[a]) / (b - a) if b > a else 1.0
