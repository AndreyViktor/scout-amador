"""Candidate events from consecutive possessions. They are for a person to review, not statistics."""

from itertools import pairwise

import polars as pl

from scout_amador.core.config import EventsConfig
from scout_amador.core.schemas import table
from scout_amador.core.types import UNCERTAIN, State

from .possession import BallVisibility


def candidate_events(possessions: pl.DataFrame, by_frame: pl.DataFrame, c: EventsConfig) -> pl.DataFrame:
    visibility = BallVisibility(by_frame)
    events = []
    for a, b in pairwise(possessions.iter_rows(named=True)):
        if a["player_id"] == b["player_id"]:
            continue  # they lost the ball and got it back: nobody else was seen with it
        gap = b["start_s"] - a["end_s"]
        visible = visibility.between(a["end_s"], b["start_s"])
        flags = []
        if UNCERTAIN in (a["team"], b["team"]):
            kind = "possession_change"
            flags.append("team_unknown")
        else:
            kind = "pass_candidate" if a["team"] == b["team"] else "turnover_candidate"
        if gap > c.long_gap_s:
            flags.append("long_gap")
        if visible < c.low_visible:
            flags.append("ball_not_visible")
        sure = not flags and gap <= c.medium_max_gap_s and visible >= c.medium_min_visible
        events.append(
            {
                "time_s": a["end_s"],
                "type": kind,
                "from_player": a["player_id"],
                "from_team": a["team"],
                "to_player": b["player_id"],
                "to_team": b["team"],
                "gap_s": gap,
                "ball_visible_in_gap": visible,
                "confidence": "medium" if sure else "low",
                "flags": ";".join(flags),
                "state": State.INFERRED.value,
            }
        )
    return table("events", events)
