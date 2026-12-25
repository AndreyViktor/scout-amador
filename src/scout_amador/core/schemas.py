"""Column names and types of every table (ADR-004). Units and meaning: docs/data-model.md."""

import polars as pl

from .errors import ScoutError

_FRAME = {"frame": pl.Int64, "time_s": pl.Float64}
_BOX = {"x1": pl.Float32, "y1": pl.Float32, "x2": pl.Float32, "y2": pl.Float32}

SCHEMAS: dict[str, dict[str, pl.DataType | type[pl.DataType]]] = {
    "frames": _FRAME,
    "persons": {**_FRAME, "det_id": pl.Int64, **_BOX, "score": pl.Float32, "torso": pl.Binary},
    "ball_candidates": {
        **_FRAME,
        "x": pl.Float32,
        "y": pl.Float32,
        "size": pl.Float32,
        "score": pl.Float32,
        "source": pl.String,
    },
    "tracklets": {
        **_FRAME,
        "tracklet_id": pl.Int64,
        "det_id": pl.Int64,
        **_BOX,
        "foot_x": pl.Float32,
        "foot_y": pl.Float32,
        "score": pl.Float32,
        "state": pl.String,
    },
    "cuts": {"time_s": pl.Float64, "from_tracklet": pl.Int64, "to_tracklet": pl.Int64},
    "tracklet_teams": {
        "tracklet_id": pl.Int64,
        "team": pl.String,
        "votes": pl.Int64,
        "frames": pl.Int64,
        "basis": pl.String,
        "state": pl.String,
    },
    "tracklet_players": {"tracklet_id": pl.Int64, "player_id": pl.Int64, "state": pl.String},
    "link_doubts": {
        "start_s": pl.Float64,
        "end_s": pl.Float64,
        "from_tracklet": pl.Int64,
        "to_tracklet": pl.Int64,
        "reason": pl.String,
    },
    "ball": {
        **_FRAME,
        "x": pl.Float32,
        "y": pl.Float32,
        "size": pl.Float32,
        "score": pl.Float32,
        "source": pl.String,
        "state": pl.String,
    },
    "possession_frames": {**_FRAME, "tracklet_id": pl.Int64, "ball_visible": pl.Boolean},
    "possessions": {
        "start_s": pl.Float64,
        "end_s": pl.Float64,
        "player_id": pl.Int64,
        "team": pl.String,
        "frames": pl.Int64,
        "state": pl.String,
    },
    "events": {
        "time_s": pl.Float64,
        "type": pl.String,
        "from_player": pl.Int64,
        "from_team": pl.String,
        "to_player": pl.Int64,
        "to_team": pl.String,
        "gap_s": pl.Float64,
        "ball_visible_in_gap": pl.Float64,
        "confidence": pl.String,
        "flags": pl.String,
        "state": pl.String,
    },
    "review_queue": {
        "time_s": pl.Float64,
        "end_s": pl.Float64,
        "kind": pl.String,
        "reason": pl.String,
        "tracklets": pl.String,
        "why": pl.String,
    },
    "attacks": {
        "start_s": pl.Float64,
        "end_s": pl.Float64,
        "goal": pl.String,
        "sightings": pl.Int64,
        "best_score": pl.Float64,
        "clip": pl.Int64,
        "state": pl.String,
    },
    "attack_clips": {
        "clip": pl.Int64,
        "start_s": pl.Float64,
        "end_s": pl.Float64,
        "goals": pl.String,
        "attacks": pl.Int64,
    },
    "ball_labels": {
        **_FRAME,
        "x": pl.Float64,
        "y": pl.Float64,
        "visibility": pl.String,
        "status": pl.String,
        "source": pl.String,
        "state": pl.String,
    },
    "speed": {
        "device": pl.String,
        "measure": pl.String,
        "runtime": pl.String,
        "precision": pl.String,
        "batch": pl.Int64,
        "frames": pl.Int64,
        "ms_per_frame": pl.Float64,
        "wait_ms": pl.Float64,
        "setup_s": pl.Float64,
        "note": pl.String,
    },
}


def table(name: str, rows: list[dict] | dict | None = None) -> pl.DataFrame:
    """Build a table from rows or columns, with the declared schema."""
    return pl.DataFrame(rows or [], schema=SCHEMAS[name])


def conform(name: str, df: pl.DataFrame) -> pl.DataFrame:
    """Return df with the declared column order and types, or raise if a column is missing or extra."""
    schema = SCHEMAS[name]
    if set(df.columns) != set(schema):
        missing, extra = sorted(set(schema) - set(df.columns)), sorted(set(df.columns) - set(schema))
        raise ScoutError(f"table {name}: missing columns {missing}, unexpected columns {extra}")
    return df.select([pl.col(c).cast(t, strict=True) for c, t in schema.items()])
