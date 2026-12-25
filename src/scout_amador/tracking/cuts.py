"""Cut a tracklet where the shirt changes colour for good: probably someone else from there on (ADR-022).

The `cuts` stage saves the result.
"""

import math
from collections.abc import Mapping

import numpy as np
import polars as pl

from scout_amador.core.config import CutsConfig
from scout_amador.core.schemas import conform, table

#: Shares and seconds are floats, so a value of exactly the limit may come out a hair below it.
_TOLERANCE = 1e-9


def cut_tracklets(
    tracklets: pl.DataFrame, votes: Mapping[int, str | None], fps: float, c: CutsConfig
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The tracklets with their parts numbered apart, and the `cuts` table.

    `votes` maps a det_id to the team its shirt looks like. A box without a clear colour has None or no entry.
    The first part keeps the tracklet's number, and each later one gets a number above every old one.
    """
    if tracklets.is_empty():
        return table("tracklets"), table("cuts")
    tracklets = tracklets.sort("tracklet_id", "frame")
    # At least one vote on each side, or there is nothing to compare.
    need = max(1, math.ceil(c.min_colour_s * fps - _TOLERANCE))
    numbers, times = tracklets["tracklet_id"].to_numpy().copy(), tracklets["time_s"].to_numpy()
    voted = [votes.get(d) for d in tracklets["det_id"]]
    following = int(numbers.max()) + 1
    _, starts = np.unique(numbers, return_index=True)
    rows = []
    for start, stop in zip(starts, [*starts[1:], len(numbers)], strict=True):
        clear = [i for i in range(start, stop) if voted[i] is not None]
        for split in _splits([voted[i] for i in clear], need, c.min_change):
            first = clear[split]
            rows.append(
                {
                    "time_s": float(times[first]),
                    "from_tracklet": int(numbers[first]),
                    "to_tracklet": following,
                }
            )
            numbers[first:stop] = following
            following += 1
    cut = tracklets.with_columns(tracklet_id=pl.Series(numbers)).sort("frame", "tracklet_id")
    return conform("tracklets", cut), table("cuts", rows)


def _splits(votes: list[str], need: int, min_change: float) -> list[int]:
    """Where the votes change for good, in order. A split at i is between i - 1 and i."""
    teams = sorted(set(votes))
    if len(teams) < 2:
        return []
    # counts[i] is how many of the first i votes each team has.
    counts = np.zeros((len(votes) + 1, len(teams)))
    counts[1:] = np.cumsum([[v == t for t in teams] for v in votes], axis=0)
    found, parts = [], [(0, len(votes))]
    while parts:
        start, stop = parts.pop()
        at = np.arange(start + need, stop - need + 1)
        if not len(at):
            continue
        before = (counts[at] - counts[start]) / (at - start)[:, None]
        after = (counts[stop] - counts[at]) / (stop - at)[:, None]
        change = np.abs(after - before).max(axis=1)
        if change.max() < min_change - _TOLERANCE:
            continue
        # The earliest of the largest.
        split = int(at[np.argmax(change >= change.max() - _TOLERANCE)])
        found.append(split)
        parts += [(start, split), (split, stop)]
    return sorted(found)
