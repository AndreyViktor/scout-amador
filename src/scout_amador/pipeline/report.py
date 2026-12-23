"""The report stage: headline numbers of a run."""

from collections import Counter

import polars as pl

from .stage import Context


def run_report(ctx: Context) -> None:
    info = ctx.workspace.info
    teams, ball = ctx.read("teams", "tracklet_teams"), ctx.read("ball", "ball")
    by_frame = ctx.read("possession", "possession_frames")
    events, queue = ctx.read("events", "events"), ctx.read("review", "review_queue")

    def share(s: pl.Series) -> float:
        return round(float(s.mean() or 0.0), 4)

    ctx.write_json(
        "summary",
        {
            "game": info.id,
            "resolution": f"{info.width}x{info.height}",
            "fps": info.fps,
            "frames": len(ball),
            "seconds": round(len(ball) / info.fps, 2),
            "model": ctx.config.detect.model,
            "tracklets": len(teams),
            "tracklets_per_team": dict(sorted(Counter(teams["team"]).items())),
            "ball_reported_share": share(ball["x"].is_not_null()),
            "possession_share": share(by_frame["tracklet_id"].is_not_null()),
            "possessions": len(ctx.read("possession", "possessions")),
            "events": dict(sorted(Counter(events["type"]).items())),
            "events_low_confidence": int((events["confidence"] == "low").sum()),
            "review_items": dict(sorted(Counter(queue["kind"]).items())),
        },
    )
