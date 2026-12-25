"""The teams stage: a team for each tracklet, from its torso colours or the goal it defends.

What a person said about a team comes last, and wins.
"""

from collections import Counter

import numpy as np
import polars as pl

from scout_amador.core.config import TeamsConfig
from scout_amador.core.geometry import inside
from scout_amador.core.schemas import table
from scout_amador.core.types import UNCERTAIN, State
from scout_amador.review.corrections import read_teams
from scout_amador.teams.color import TeamVoter

from .corrections import correct_teams
from .stage import Context


def _keeper_team(feet: np.ndarray, c: TeamsConfig) -> str | None:
    for zone in c.keeper_zones:
        if inside(zone.polygon, feet).mean() >= c.keeper_zone_share:
            return zone.team
    return None


def assign_teams(tracklets: pl.DataFrame, persons: pl.DataFrame, c: TeamsConfig) -> pl.DataFrame:
    voter = TeamVoter(c)
    joined = tracklets.join(persons.select("det_id", "torso"), on="det_id", how="left", validate="1:1")
    rows = []
    for (tid,), t in joined.sort("tracklet_id", "frame").group_by("tracklet_id", maintain_order=True):
        votes = Counter(v for v in map(voter.vote, t["torso"]) if v)
        team, basis = voter.decide(votes, len(t)), "colour"
        if team is None:
            team, basis = _keeper_team(t.select("foot_x", "foot_y").to_numpy(), c), "keeper_zone"
        rows.append(
            {
                "tracklet_id": tid,
                "team": team or UNCERTAIN,
                "votes": votes.get(team, 0) if team else 0,
                "frames": len(t),
                "basis": basis if team else "none",
                "state": (State.INFERRED if team else State.UNAVAILABLE).value,
            }
        )
    return table("tracklet_teams", rows)


def run_teams(ctx: Context) -> None:
    tracklets, persons = ctx.read("players", "tracklets"), ctx.read("detect", "persons")
    teams = assign_teams(tracklets, persons, ctx.config.teams)
    if ctx.corrections:
        said = read_teams(ctx.corrections, ctx.config.teams.names)
        teams, unplaced = correct_teams(teams, said, tracklets, ctx.read("detect", "frames"))
        ctx.note_corrections(unplaced, "team(s) not applied: nobody is tracked at that time and place")
    ctx.write("tracklet_teams", teams)
