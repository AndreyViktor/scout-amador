"""Which tracklets belong to the same player, looking at the whole recording (ADR-016).

Two tracklets may be joined when the second starts soon after the first ends, near enough for the time that
passed, with no clash of teams and a similar torso colour. A tracklet is joined only to a partner that is
clearly better than any other. When it isn't clear, nothing is joined, and the pair comes back as a doubt.
The two parts of a cut tracklet are two people, so they never end up in one player (ADR-022).

The `linking` stage saves the result.
"""

import math
from bisect import bisect_right
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise

import numpy as np
import polars as pl

from scout_amador.core.config import LinkingConfig
from scout_amador.core.types import UNCERTAIN

#: Times are floats, so a gap of exactly max_gap_s may come out a hair longer.
_TIME_TOLERANCE_S = 1e-6


class DoubtReason(StrEnum):
    TIE = "tie"  # another partner fits about as well
    NO_COLOUR = "no_colour"  # everything else fits, but one of them has no torso colour
    TEAMS = "teams"  # the join is part of a chain that would put two teams in one player
    CUT = "cut"  # the join is part of a chain that would put both parts of a cut in one player


@dataclass(frozen=True)
class Doubt:
    """Two tracklets that may be one player, and why they weren't joined."""

    before: int
    after: int
    reason: DoubtReason


@dataclass(frozen=True)
class Linking:
    #: Player number of every tracklet: the tracklet_id of the player's first tracklet.
    players: dict[int, int]
    doubts: list[Doubt]


@dataclass(frozen=True)
class _Pair:
    before: int
    after: int
    cost: float
    has_colour: bool


def link_tracklets(
    tracklets: pl.DataFrame,
    teams: pl.DataFrame,
    colours: Mapping[int, np.ndarray | None],
    c: LinkingConfig,
    cuts: Collection[tuple[int, int]] = (),
) -> Linking:
    """Join the tracklets of each player.

    `teams` is the tracklet_teams table. `colours` maps each tracklet to its mean torso colour, which adds
    up to 1. A tracklet missing from `teams` counts as uncertain, and one missing from `colours` as without
    colour. `cuts` has the two parts of each cut. That pair isn't joined, isn't a doubt, and isn't a rival of
    other pairs: it is no evidence against another partner.
    """
    ends = _ends(tracklets)
    team = dict(teams.select("tracklet_id", "team").iter_rows())
    parts = set(cuts)
    pairs = [p for p in _possible_pairs(ends, team, colours, c) if (p.before, p.after) not in parts]
    joined = _clear_joins(pairs, c.tie_margin)

    following = {p.before: p.after for p in joined}
    has_before = set(following.values())
    doubts = [
        Doubt(p.before, p.after, DoubtReason.TIE if p.has_colour else DoubtReason.NO_COLOUR)
        for p in pairs
        if p.before not in following and p.after not in has_before
    ]

    players = {}
    for first in (e["tracklet_id"] for e in ends):
        if first in has_before:
            continue
        chain = [first]
        while chain[-1] in following:
            chain.append(following[chain[-1]])
        clashes = _team_clashes([team.get(t, UNCERTAIN) for t in chain])
        rejoined = _rejoined_cuts(chain, parts)
        player = first
        for i, tracklet in enumerate(chain):
            if i in clashes or i in rejoined:
                reason = DoubtReason.TEAMS if i in clashes else DoubtReason.CUT
                doubts.append(Doubt(chain[i - 1], tracklet, reason))
                player = tracklet
            players[tracklet] = player
    return Linking(players, sorted(doubts, key=lambda d: (d.before, d.after)))


def _ends(tracklets: pl.DataFrame) -> list[dict]:
    """Time, foot and box height in the first and last row of each tracklet, in order of start."""
    columns = ["time_s", "foot_x", "foot_y", "h"]
    return (
        tracklets.with_columns(h=pl.col("y2") - pl.col("y1"))
        .group_by("tracklet_id")
        .agg(
            *[pl.col(k).sort_by("frame").first().alias(f"first_{k}") for k in columns],
            *[pl.col(k).sort_by("frame").last().alias(f"last_{k}") for k in columns],
        )
        .sort("first_time_s", "tracklet_id")
        .to_dicts()
    )


def _possible_pairs(
    ends: list[dict], team: Mapping[int, str], colours: Mapping[int, np.ndarray | None], c: LinkingConfig
) -> list[_Pair]:
    """Every pair that could be one player, with its cost. Pairs without a colour are only rivals."""
    starts = [e["first_time_s"] for e in ends]
    pairs = []
    for old in ends:
        end = old["last_time_s"]
        a, team_a = old["tracklet_id"], team.get(old["tracklet_id"], UNCERTAIN)
        # Strictly after the end: a tracklet that starts in the same frame shares time with this one.
        first, last = bisect_right(starts, end), bisect_right(starts, end + c.max_gap_s + _TIME_TOLERANCE_S)
        for new in ends[first:last]:
            b, team_b = new["tracklet_id"], team.get(new["tracklet_id"], UNCERTAIN)
            if team_a != team_b and UNCERTAIN not in (team_a, team_b):
                continue
            gap = new["first_time_s"] - end
            away = math.dist(
                (old["last_foot_x"], old["last_foot_y"]), (new["first_foot_x"], new["first_foot_y"])
            )
            height = (old["last_h"] + new["first_h"]) / 2
            reach = (c.reach + c.reach_per_s * gap) * height
            if away > reach:
                continue
            p, q = colours.get(a), colours.get(b)
            has_colour = p is not None and q is not None
            # Without a colour, assume the best one, so that the pair still counts against the others.
            colour = 1 - float(np.sqrt(p * q).sum()) if has_colour else 0.0
            if colour > c.max_colour_distance:
                continue
            pairs.append(_Pair(a, b, away / reach + c.gap_cost_per_s * gap + colour, has_colour))
    return pairs


def _clear_joins(pairs: list[_Pair], margin: float) -> list[_Pair]:
    """The pairs that beat every other pair on both sides. All are judged at once, so order doesn't matter."""
    after = _two_cheapest((p.before, p.cost) for p in pairs)
    before = _two_cheapest((p.after, p.cost) for p in pairs)

    def clear(p: _Pair, costs: list[float]) -> bool:
        if p.cost > costs[0]:
            return False
        return len(costs) == 1 or (costs[1] > p.cost and costs[1] - p.cost >= margin)

    return [p for p in pairs if p.has_colour and clear(p, after[p.before]) and clear(p, before[p.after])]


def _two_cheapest(costs: Iterable[tuple[int, float]]) -> dict[int, list[float]]:
    out: dict[int, list[float]] = {}
    for tracklet, cost in costs:
        out[tracklet] = sorted([*out.get(tracklet, []), cost])[:2]
    return out


def _team_clashes(teams: list[str]) -> set[int]:
    """Where to cut a chain: every join between two different known teams with only uncertain ones between.

    We can't tell which of those joins is the wrong one. A cut at i is the join of i - 1 and i.
    """
    cut: set[int] = set()
    known = [i for i, t in enumerate(teams) if t != UNCERTAIN]
    for i, j in pairwise(known):
        if teams[i] != teams[j]:
            cut.update(range(i + 1, j + 1))
    return cut


def _rejoined_cuts(chain: list[int], cuts: Collection[tuple[int, int]]) -> set[int]:
    """Where to break a chain that has both parts of a cut: every join between them, as in _team_clashes.

    It happens when a tracklet has a hole at the cut and a third one fits in it.
    """
    at = {tracklet: i for i, tracklet in enumerate(chain)}
    broken: set[int] = set()
    for before, after in cuts:
        if before in at and after in at:
            broken.update(range(at[before] + 1, at[after] + 1))
    return broken
