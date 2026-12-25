"""Render a finished run as a video. On request only: it costs far more than the analysis tables."""

import math
from collections.abc import Collection
from pathlib import Path

import polars as pl

from scout_amador.core.config import EngineConfig
from scout_amador.render.overlay import draw
from scout_amador.storage.workspace import Workspace
from scout_amador.video.encode import H264Writer
from scout_amador.video.reader import read_frames

from .runner import latest_runs
from .stage import read_table

TRAIL_SECONDS = 1.0
#: The trail restarts after a jump this long (share of frame width) or a gap this long (seconds),
#: so a false detection elsewhere isn't joined to the ball's path.
TRAIL_MAX_JUMP = 0.08
TRAIL_MAX_GAP_S = 0.5


def render_overlay(
    ws: Workspace,
    config: EngineConfig,
    out: Path,
    start_s: float = 0.0,
    stop_s: float | None = None,
    marked: Collection[int] | None = None,
) -> None:
    """Draw the last run on the video. With `marked`, only those tracklets stand out."""
    info, runs = ws.info, latest_runs(ws)
    teams = read_table(runs["teams"], "tracklet_teams").select("tracklet_id", "team")
    linked = read_table(runs["linking"], "tracklet_players").select("tracklet_id", "player_id")
    tracklets = read_table(runs["cuts"], "tracklets")
    for table in (teams, linked):
        tracklets = tracklets.join(table, on="tracklet_id", how="left")
    start = max(0, round(start_s * info.fps))
    stop = info.frames if stop_s is None else min(info.frames, round(stop_s * info.fps))
    span = pl.col("frame").is_between(start, stop - 1)
    players: dict[int, list[dict]] = {}
    for p in tracklets.filter(span).iter_rows(named=True):
        players.setdefault(p["frame"], []).append(p)
    balls = {b["frame"]: b for b in read_table(runs["ball"], "ball").filter(span).iter_rows(named=True)}
    holders = read_table(runs["possession"], "possession_frames").filter(span)
    holder = dict(zip(holders["frame"], holders["tracklet_id"], strict=True))

    trail: list[tuple[float, float, float]] = []
    out.parent.mkdir(parents=True, exist_ok=True)
    with H264Writer(out, info.width, info.height, info.fps) as writer:
        for n, image in read_frames(ws.videos(), start, stop):
            t, ball = n / info.fps, balls.get(n)
            ball = ball if ball and ball["x"] is not None else None
            if ball:
                at = (ball["x"], ball["y"])
                jump = trail and math.dist(trail[-1][:2], at) > TRAIL_MAX_JUMP * info.width
                if jump or (trail and t - trail[-1][2] > TRAIL_MAX_GAP_S):
                    trail.clear()
                trail.append((*at, t))
            trail = [p for p in trail if t - p[2] <= TRAIL_SECONDS]
            path = [p[:2] for p in trail]
            people = players.get(n, [])
            draw(image, t, people, path, ball, holder.get(n), config.pitch.polygon, marked)
            writer.write(image)
