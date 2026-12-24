"""One path for the ball over a whole recording, chosen from all its candidates (ADR-007b).

Each sighting on the path earns its score plus a bonus. A motion blob earns a small fixed worth instead,
because its score can't be compared with the detector's (ADR-007). Linking two sightings costs more
the longer the gap and the farther the jump. Where no link is allowed, or none is worth it, the path can stop
and start again later for a fixed price. So a few weak candidates that lead nowhere are left out, and long
gaps stay open.

The `ball` stage runs it through track_ball, in ball.py.
"""

from itertools import pairwise

import numpy as np
import polars as pl

from scout_amador.core.config import BallPathConfig
from scout_amador.core.schemas import conform
from scout_amador.core.types import Source, State

#: Times are floats, so a gap of exactly max_gap_s may come out a hair longer.
_TIME_TOLERANCE_S = 1e-6


def best_path(
    frames: pl.DataFrame, candidates: pl.DataFrame, frame_height: int, c: BallPathConfig
) -> pl.DataFrame:
    """The ball table: one row per frame, "detected", "inferred" in short gaps, or "unavailable".

    A position from a motion blob is "inferred" too, with source "motion" and no score: something moved
    there, and that it is the ball is a guess.
    Expects frames in time order, and candidates that went through filter_candidates.
    """
    rows = frames.with_row_index("row")
    # The time comes from `frames`. Candidates in a frame it doesn't have are ignored.
    found = candidates.drop("time_s").join(rows, on="frame", how="inner").sort("row", maintain_order=True)
    times = frames["time_s"].to_numpy()
    path, linked = _search(found, times, c.max_speed * frame_height, c)

    seen = found[path].with_columns(score=pl.when(~_is_motion()).then("score"))
    filled, x, y = _fill(seen, linked, times)
    out = rows.join(seen.drop("frame", "time_s"), on="row", how="left", maintain_order="left")
    out = out.with_columns(
        x=pl.when(filled).then(x).otherwise("x"),
        y=pl.when(filled).then(y).otherwise("y"),
        state=pl.when(filled | _is_motion())
        .then(pl.lit(State.INFERRED.value))
        .when(pl.col("x").is_null())
        .then(pl.lit(State.UNAVAILABLE.value))
        .otherwise(pl.lit(State.DETECTED.value)),
    )
    return conform("ball", out.drop("row"))


def _is_motion() -> pl.Expr:
    return pl.col("source").eq_missing(pl.lit(Source.MOTION.value))


def _search(
    found: pl.DataFrame, times: np.ndarray, px_per_s: float, c: BallPathConfig
) -> tuple[np.ndarray, np.ndarray]:
    """The candidates on the best path, in time order, and whether each is linked to the one before it."""
    xy = found.select("x", "y").to_numpy().astype(float)
    t = found["time_s"].to_numpy()
    sighting = found["score"].to_numpy().astype(float) + c.sighting_bonus
    worth = np.where(found.select(_is_motion()).to_series().to_numpy(), c.motion_worth, sighting)
    # The usual time between two looks. Only what a gap lasts beyond it costs anything.
    step = float(np.median(np.diff(times))) if len(times) > 1 else 0.0

    best = np.zeros(len(found))
    previous = np.full(len(found), -1)
    linked = np.zeros(len(found), dtype=bool)
    top, top_at = 0.0, -1  # the best path that ends in an earlier frame, or no path at all

    _, starts = np.unique(found["row"].to_numpy(), return_index=True)
    edges = np.append(starts, len(found))
    for a, b in pairwise(edges):
        gain = np.full(b - a, top - c.start_cost)
        previous[a:b] = top_at
        first = np.searchsorted(t, t[a] - c.max_gap_s - _TIME_TOLERANCE_S, "left")
        last = np.searchsorted(t, t[a], "left")
        if first < last:
            dt = t[a] - t[first:last]
            reach = px_per_s * dt
            d = np.linalg.norm(xy[a:b, None] - xy[None, first:last], axis=2)
            link = best[first:last] - c.gap_cost_per_s * np.maximum(dt - step, 0) - c.move_cost * d / reach
            link[d > reach] = -np.inf
            at = link.argmax(axis=1)
            value = link[np.arange(b - a), at]
            better = value > gain
            gain[better] = value[better]
            previous[a:b][better] = first + at[better]
            linked[a:b] = better
        best[a:b] = gain + worth[a:b]
        i = a + int(best[a:b].argmax())
        if best[i] > top:
            top, top_at = best[i], i

    path = []
    i = top_at
    while i >= 0:
        path.append(i)
        i = int(previous[i])
    order = np.array(path[::-1], dtype=int)
    return order, linked[order]


def _fill(
    seen: pl.DataFrame, linked: np.ndarray, times: np.ndarray
) -> tuple[pl.Series, pl.Series, pl.Series]:
    """For every frame: whether it is inside a linked gap, and the position on the straight line there."""
    if seen.is_empty():
        nothing = np.zeros(len(times))
        return pl.Series(nothing.astype(bool)), pl.Series(nothing), pl.Series(nothing)
    at = seen["row"].to_numpy().astype(int)
    rows = np.arange(len(times))
    after = np.searchsorted(at, rows, "left")  # the first sighting in this frame or later
    inside = (after > 0) & (after < len(at))
    after = np.minimum(after, len(at) - 1)
    filled = inside & (at[after] != rows) & linked[after]
    x, y = (np.interp(times, times[at], seen[k].to_numpy().astype(float)) for k in ("x", "y"))
    return pl.Series(filled), pl.Series(x), pl.Series(y)
