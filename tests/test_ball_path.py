import polars as pl
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.schemas import table
from scout_amador.tracking.ball import strongest_candidate


def candidates(*rows):
    names = ("frame", "x", "y", "score", "source")
    return table("ball_candidates", [{"time_s": r[0] / 10, **dict(zip(names, r, strict=True))} for r in rows])


def test_a_steady_weak_ball_beats_stronger_candidates_that_jump():
    # Imported inside the test: the module does not exist yet, and pytest should name this test.
    from scout_amador.tracking.ball_path import best_path

    frames = table("frames", [{"frame": f, "time_s": f / 10} for f in range(20)])
    ball = [(f, 100.0 + 30 * f, 500.0, 0.2, "detector") for f in range(20)]
    corners = [(900.0, 100.0), (100.0, 900.0), (900.0, 900.0)]
    jumps = [(f, *corners[f % 3], 0.5, "detector") for f in range(20)]
    df = candidates(*ball, *jumps).with_columns(size=pl.lit(40.0, dtype=pl.Float32))

    path = best_path(frames, df, 1000, load_config().ball_path)

    assert path["state"].to_list() == ["detected"] * 20
    assert path["x"].to_list() == [100.0 + 30 * f for f in range(20)]
    assert path["y"].to_list() == [500.0] * 20
    assert path["size"].to_list() == [40.0] * 20
    assert path["score"].to_list() == pytest.approx([0.2] * 20)
    assert path["source"].to_list() == ["detector"] * 20
    # The same table, scored frame by frame, picks the stronger candidate that jumps.
    strongest = strongest_candidate(frames, df)
    assert strongest["x"].to_list() == [corners[f % 3][0] for f in range(20)]
