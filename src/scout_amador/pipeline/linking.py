"""The linking stage: which player each tracklet belongs to, and the joins it wasn't sure about."""

from collections import Counter

import polars as pl

from scout_amador.core.schemas import table
from scout_amador.core.types import State
from scout_amador.teams.color import mean_colour
from scout_amador.tracking.linking import link_tracklets

from .stage import Context


def run_linking(ctx: Context) -> None:
    tracklets, persons = ctx.read("cuts", "tracklets"), ctx.read("detect", "persons")
    torsos = tracklets.select("tracklet_id", "det_id").join(
        persons.select("det_id", "torso"), on="det_id", how="left", validate="1:1"
    )
    colours = {t: mean_colour(rows["torso"]) for (t,), rows in torsos.group_by("tracklet_id")}
    teams = ctx.read("teams", "tracklet_teams")
    cuts = ctx.read("cuts", "cuts").select("from_tracklet", "to_tracklet").rows()
    linking = link_tracklets(tracklets, teams, colours, ctx.config.linking, cuts)

    pieces = Counter(linking.players.values())
    # A tracklet joined to none isn't known to be a whole player: another one may be the same person.
    players = [
        {
            "tracklet_id": tracklet,
            "player_id": player,
            "state": (State.INFERRED if pieces[player] > 1 else State.UNAVAILABLE).value,
        }
        for tracklet, player in sorted(linking.players.items())
    ]
    ctx.write("tracklet_players", table("tracklet_players", players))

    times = tracklets.group_by("tracklet_id").agg(start=pl.col("time_s").min(), end=pl.col("time_s").max())
    start, end = (dict(times.select("tracklet_id", k).iter_rows()) for k in ("start", "end"))
    doubts = [
        {
            "start_s": end[d.before],
            "end_s": start[d.after],
            "from_tracklet": d.before,
            "to_tracklet": d.after,
            "reason": d.reason.value,
        }
        for d in linking.doubts
    ]
    ctx.write("link_doubts", table("link_doubts", doubts))
