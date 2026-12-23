"""Join person boxes into tracklets with ByteTrack (ADR-008)."""

import numpy as np
import polars as pl
import supervision as sv
from trackers import ByteTrackTracker

from scout_amador.core.config import PlayersConfig, Polygon
from scout_amador.core.geometry import inside
from scout_amador.core.schemas import conform, table
from scout_amador.core.types import State

_BOX = ["x1", "y1", "x2", "y2"]


def _tracker(c: PlayersConfig, fps: float) -> ByteTrackTracker:
    # Far-side players are small and score low, so tracks start and match more easily than by default.
    return ByteTrackTracker(
        frame_rate=fps,
        lost_track_buffer=round(fps * c.lost_seconds),
        track_activation_threshold=c.track_activation_threshold,
        high_conf_det_threshold=c.high_conf_det_threshold,
        minimum_consecutive_frames=c.minimum_consecutive_frames,
    )


def track_players(
    frames: pl.DataFrame, persons: pl.DataFrame, fps: float, c: PlayersConfig, polygon: Polygon | None
) -> pl.DataFrame:
    """The tracklets table: one row per tracked player per frame. Unconfirmed tracks are dropped."""
    persons = persons.filter(pl.col("score") >= c.min_score)
    feet = persons.select((pl.col("x1") + pl.col("x2")) / 2, "y2").to_numpy()
    persons = persons.filter(pl.Series(inside(polygon, feet), dtype=pl.Boolean)).sort("frame", "det_id")

    boxes = persons.select(_BOX).to_numpy().astype(np.float32)
    scores, det_ids = persons["score"].to_numpy(), persons["det_id"].to_numpy()
    numbers, times = frames["frame"].to_numpy(), frames["time_s"].to_numpy()
    starts = np.searchsorted(persons["frame"].to_numpy(), numbers, "left")
    stops = np.searchsorted(persons["frame"].to_numpy(), numbers, "right")

    tracker = _tracker(c, fps)
    ids, tracks = [], []
    for t, a, b in zip(times, starts, stops, strict=True):
        found = sv.Detections(xyxy=boxes[a:b], confidence=scores[a:b], data={"det_id": det_ids[a:b]})
        found = tracker.update(found, timestamp=float(t))
        if len(found) == 0 or found.tracker_id is None:
            continue
        sure = found.tracker_id >= 0
        ids.append(found.data["det_id"][sure])
        tracks.append(found.tracker_id[sure])
    if not ids:
        return table("tracklets")
    links = pl.DataFrame({"det_id": np.concatenate(ids), "tracklet_id": np.concatenate(tracks)})
    out = persons.drop("torso").join(links, on="det_id", how="inner", validate="1:1")
    return conform(
        "tracklets",
        out.with_columns(
            foot_x=(pl.col("x1") + pl.col("x2")) / 2, foot_y=pl.col("y2"), state=pl.lit(State.DETECTED.value)
        ).sort("frame", "tracklet_id"),
    )
