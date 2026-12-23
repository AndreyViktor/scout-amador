"""Attacks: visits of the ball to the region around a goal. Needs no players and no teams."""

import polars as pl

from scout_amador.core.config import AttacksConfig
from scout_amador.core.geometry import inside
from scout_amador.core.schemas import table
from scout_amador.core.types import State


def goal_visits(ball: pl.DataFrame, frame_height: int, c: AttacksConfig) -> list[dict]:
    """Group sightings of the ball near each goal into visits, in time order."""
    seen = ball.filter(
        pl.col("x").is_not_null(),
        pl.col("score") >= c.min_score,
        # A close ball can be drawn over the far goal, as in a throw-in next to the camera.
        pl.col("size").fill_null(0) <= c.max_ball_size * frame_height,
    ).sort("time_s")
    points = seen.select("x", "y").to_numpy()
    visits = []
    for goal, polygon in c.goals.items():
        near = seen.filter(pl.Series(inside(polygon, points, c.margin * frame_height), dtype=pl.Boolean))
        current = None
        for t, score in near.select("time_s", "score").iter_rows():
            if current is None or t - current["end_s"] > c.visit_gap_s:
                current = {"start_s": t, "end_s": t, "goal": goal, "sightings": 0, "best_score": 0.0}
                visits.append(current)
            current["end_s"] = t
            current["sightings"] += 1
            current["best_score"] = max(current["best_score"], score)
    kept = [v for v in visits if v["sightings"] >= c.min_sightings]
    return sorted(kept, key=lambda v: (v["start_s"], v["goal"]))


def attack_clips(
    visits: list[dict], duration_s: float, c: AttacksConfig
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The attacks table, and the clips to cut. Visits whose clips would overlap share one."""
    attacks, clips = [], []
    for v in visits:
        start, end = max(0.0, v["start_s"] - c.before_s), min(duration_s, v["end_s"] + c.after_s)
        if clips and start <= clips[-1]["end_s"]:
            clip = clips[-1]
            clip["end_s"] = max(clip["end_s"], end)
            clip["attacks"] += 1
            if v["goal"] not in clip["goals"].split("-"):
                clip["goals"] += "-" + v["goal"]
        else:
            clip = {"clip": len(clips) + 1, "start_s": start, "end_s": end, "goals": v["goal"], "attacks": 1}
            clips.append(clip)
        attacks.append({**v, "clip": clip["clip"], "state": State.INFERRED.value})
    return table("attacks", attacks), table("attack_clips", clips)
