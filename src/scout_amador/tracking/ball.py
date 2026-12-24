"""From many ball candidates per frame to one ball position, or none.

track_ball is what the `ball` stage runs and `scout bench` scores: the filters here, then the search over
the whole recording in ball_path.py (ADR-007b).
"""

import polars as pl

from scout_amador.core.config import BallConfig, BallPathConfig, Polygon
from scout_amador.core.geometry import inside
from scout_amador.core.schemas import conform
from scout_amador.core.types import Source, State

from .ball_path import best_path


def drop_fixtures(candidates: pl.DataFrame, frame_count: int, max_share: float, cell_px: int) -> pl.DataFrame:
    """Remove spots that fire in more than max_share of all frames, such as ceiling lights."""
    if candidates.is_empty():
        return candidates
    cells = candidates.with_columns(
        cx=(pl.col("x") / cell_px).floor().cast(pl.Int32), cy=(pl.col("y") / cell_px).floor().cast(pl.Int32)
    )
    # Each candidate also counts for the neighbouring cells, so a spot on a cell border isn't split.
    step = pl.DataFrame({"d": [-1, 0, 1]}, schema={"d": pl.Int32})
    around = step.rename({"d": "dx"}).join(step.rename({"d": "dy"}), how="cross")
    fires = (
        cells.select("frame", "cx", "cy")
        .unique()
        .join(around, how="cross")
        .select("frame", cx=pl.col("cx") + pl.col("dx"), cy=pl.col("cy") + pl.col("dy"))
        .group_by("cx", "cy")
        .agg(fired=pl.col("frame").n_unique())
    )
    kept = cells.join(fires, on=["cx", "cy"], how="left", maintain_order="left")
    return kept.filter(pl.col("fired") <= max_share * frame_count).select(candidates.columns)


def filter_candidates(
    candidates: pl.DataFrame, frame_count: int, frame_height: int, c: BallConfig, polygon: Polygon | None,
    ball_margin: float,
) -> pl.DataFrame:  # fmt: skip
    """Drop weak, off-pitch and fixed candidates, then cap the list per frame.

    Scores of two sources can't be compared, so each source is filtered apart (ADR-007). The minimum score
    is the detector's: a motion blob's score is only how much the brightness changed.
    """
    strong = (pl.col("source") == Source.MOTION.value) | (pl.col("score") >= c.min_score)
    kept = candidates.filter(pl.col("source").is_in([s.value for s in c.sources]), strong)
    on_pitch = inside(polygon, kept.select("x", "y").to_numpy(), margin=ball_margin * frame_height)
    kept = kept.filter(pl.Series(on_pitch, dtype=pl.Boolean))
    kept = pl.concat(
        drop_fixtures(kept.filter(source=s.value), frame_count, c.static_max_share, c.static_cell_px)
        for s in dict.fromkeys(c.sources)
    )
    ranked = kept.sort(["frame", "score"], descending=[False, True], maintain_order=True)
    return ranked.filter(pl.int_range(pl.len()).over("frame", "source") < c.max_candidates)


def strongest_candidate(frames: pl.DataFrame, candidates: pl.DataFrame) -> pl.DataFrame:
    """The ball table of the baseline: the strongest candidate in each frame, or "unavailable".

    No stage uses it. Tests and evidence compare the path search with it.
    """
    best = (
        candidates.sort(["frame", "score"], descending=[False, True], maintain_order=True)
        .group_by("frame", maintain_order=True)
        .first()
        .drop("time_s")
    )
    state = pl.when(pl.col("x").is_null()).then(pl.lit(State.UNAVAILABLE.value))
    out = frames.join(best, on="frame", how="left", maintain_order="left")
    return conform("ball", out.with_columns(state=state.otherwise(pl.lit(State.DETECTED.value))))


def track_ball(
    frames: pl.DataFrame, candidates: pl.DataFrame, frame_height: int, c: BallConfig, polygon: Polygon | None,
    ball_margin: float, path: BallPathConfig,
) -> pl.DataFrame:  # fmt: skip
    """The ball table from every candidate of the frames: the filters, then the path search."""
    kept = filter_candidates(candidates, len(frames), frame_height, c, polygon, ball_margin)
    return best_path(frames, kept, frame_height, path)
