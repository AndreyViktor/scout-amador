"""The cuts stage: a tracklet whose shirt changes colour for good becomes two."""

from scout_amador.teams.color import TeamVoter
from scout_amador.tracking.cuts import cut_tracklets

from .stage import Context


def run_cuts(ctx: Context) -> None:
    c = ctx.config
    tracklets, persons = ctx.read("players", "tracklets"), ctx.read("detect", "persons")
    torsos = tracklets.select("det_id").join(
        persons.select("det_id", "torso"), on="det_id", how="left", validate="1:1"
    )
    voter = TeamVoter(c.teams)
    votes = {det_id: voter.vote(torso) for det_id, torso in torsos.iter_rows()}
    tracklets, cuts = cut_tracklets(tracklets, votes, ctx.workspace.info.fps, c.cuts)
    ctx.write("tracklets", tracklets)
    ctx.write("cuts", cuts)
