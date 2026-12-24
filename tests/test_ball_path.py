import math

import numpy as np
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


def looks(times):
    return table("frames", [{"frame": f, "time_s": t} for f, t in enumerate(times)])


def moving_ball(frames, score=0.4):
    return candidates(*[(f, 100.0 + 30 * f, 500.0, score, "detector") for f in frames]).with_columns(
        size=pl.lit(40.0, dtype=pl.Float32)
    )


def test_a_short_gap_is_filled_in_a_straight_line():
    from scout_amador.tracking.ball_path import best_path

    # From frame 6 to 11 is exactly max_gap_s, but in floats 1.1 - 0.6 is a little more than 0.5.
    config = load_config({"ball_path": {"max_gap_s": 0.5}}).ball_path
    df = moving_ball([f for f in range(25) if not 6 < f < 11])

    path = best_path(looks([f / 10 for f in range(25)]), df, 1000, config)

    gap = path.filter(pl.col("frame").is_between(7, 10))
    assert path["x"].to_list() == pytest.approx([100.0 + 30 * f for f in range(25)])
    assert gap["state"].to_list() == ["inferred"] * 4
    assert gap["y"].to_list() == [500.0] * 4
    assert gap.select("size", "score", "source").null_count().row(0) == (4, 4, 4)
    assert (path["state"] == "detected").sum() == 21


def test_a_gap_is_filled_by_time_and_not_by_frame_count():
    from scout_amador.tracking.ball_path import best_path

    df = table(
        "ball_candidates",
        [{"frame": f, "time_s": 0.0, "x": x, "y": 0.0, "score": 0.9} for f, x in ((0, 0.0), (2, 100.0))],
    )

    path = best_path(looks([0.0, 0.1, 0.4]), df, 1000, load_config().ball_path)

    assert path["state"].to_list() == ["detected", "inferred", "detected"]
    assert path["x"].to_list() == pytest.approx([0.0, 25.0, 100.0])


def test_a_long_gap_stays_open_and_the_path_goes_on_after_it():
    from scout_amador.tracking.ball_path import best_path

    config = load_config({"ball_path": {"max_gap_s": 0.5}}).ball_path
    df = moving_ball([f for f in range(25) if not 10 < f < 16])

    path = best_path(looks([f / 10 for f in range(25)]), df, 1000, config)

    assert path["state"].to_list() == ["detected"] * 11 + ["unavailable"] * 5 + ["detected"] * 9
    assert path["x"][11:16].null_count() == 5


def test_two_sightings_too_far_apart_are_not_joined():
    from scout_amador.tracking.ball_path import best_path

    df = candidates((0, 0.0, 0.0, 0.9, "detector"), (2, 900.0, 0.0, 0.9, "detector"))

    path = best_path(looks([0.0, 0.1, 0.2]), df, 1000, load_config().ball_path)

    assert path["state"].to_list() == ["detected", "unavailable", "detected"]


@pytest.mark.parametrize(
    "df",
    [
        candidates((5, 100.0, 100.0, 0.2, "detector")),
        candidates(),
        # A strong candidate in a frame that `frames` doesn't have.
        candidates((99, 100.0, 100.0, 0.9, "detector")),
    ],
    ids=["one weak candidate", "no candidates", "unknown frame"],
)
def test_without_a_path_the_ball_is_unavailable(df):
    from scout_amador.tracking.ball_path import best_path

    path = best_path(looks([f / 10 for f in range(10)]), df, 1000, load_config().ball_path)

    assert path["state"].to_list() == ["unavailable"] * 10
    assert path["x"].null_count() == 10


def test_no_frames_and_a_single_frame():
    from scout_amador.tracking.ball_path import best_path

    config = load_config().ball_path
    df = candidates((0, 100.0, 100.0, 0.9, "detector"))
    assert best_path(looks([]), df, 1000, config).is_empty()
    assert best_path(looks([0.0]), df, 1000, config)["state"].to_list() == ["detected"]


def plain_path(frames, df, height, c):
    """The rule of best_path in plain loops, as {frame: (state, x, y)}."""
    times = dict(frames.iter_rows())
    steps = sorted(b - a for a, b in zip(list(times.values()), list(times.values())[1:], strict=False))
    middle = len(steps) // 2
    step = steps[middle] if len(steps) % 2 else (steps[middle - 1] + steps[middle]) / 2
    nodes = [
        (f, times[f], x, y, c.motion_worth if source == "motion" else s + c.sighting_bonus, source)
        for f in times
        for g, x, y, s, source in df.select("frame", "x", "y", "score", "source").iter_rows()
        if g == f
    ]
    best, previous, linked = [], [], []
    for f, t, x, y, worth, _ in nodes:
        value, before, joined = 0.0, None, False
        for j, node in enumerate(nodes[: len(best)]):
            if node[0] < f and best[j] > value:
                value, before = best[j], j
        value -= c.start_cost
        for j, (g, u, a, b, *_) in enumerate(nodes[: len(best)]):
            d, reach = math.dist((x, y), (a, b)), c.max_speed * height * (t - u)
            if g == f or t - u > c.max_gap_s + 1e-6 or d > reach:
                continue
            link = best[j] - c.gap_cost_per_s * max(t - u - step, 0) - c.move_cost * d / reach
            if link > value:
                value, before, joined = link, j, True
        best.append(value + worth)
        previous.append(before)
        linked.append(joined)

    out = {f: ("unavailable", None, None) for f in times}
    i = max(range(len(nodes)), key=best.__getitem__, default=None)
    if i is None or best[i] <= 0:
        return out
    while i is not None:
        f, t, x, y, _, source = nodes[i]
        out[f] = ("inferred" if source == "motion" else "detected", x, y)
        if linked[i]:
            g, u, a, b, *_ = nodes[previous[i]]
            for h in times:
                if g < h < f:
                    share = (times[h] - u) / (t - u)
                    out[h] = ("inferred", a + share * (x - a), b + share * (y - b))
        i = previous[i]
    return out


@pytest.mark.parametrize("motion_share", [0, 0.5])
def test_the_search_gives_the_same_path_as_plain_loops(motion_share):
    from scout_amador.tracking.ball_path import best_path

    rng = np.random.default_rng(203)
    config = load_config().ball_path
    states = set()

    def source(score):  # decided by the score's far digits, so the candidates are the same in both cases
        return "motion" if score * 1e6 % 1 < motion_share else "detector"

    for _ in range(40):
        times = np.cumsum(rng.uniform(0.02, 0.25, 40)).tolist()
        frames = looks(times).with_columns(frame=pl.col("frame") * 3)
        rows = [
            {"frame": 3 * f, "time_s": times[f], "x": x, "y": y, "score": s, "source": source(s)}
            for f in range(40)
            for x, y, s in rng.uniform([0, 0, 0.05], [400, 400, 0.5], (rng.choice([0, 0, 0, 1, 3]), 3))
        ]
        # In any order, as nothing promises that candidates are sorted.
        df = table("ball_candidates", rows).sample(fraction=1.0, shuffle=True, seed=1)

        path = best_path(frames, df, 1000, config)

        expected = plain_path(frames, df, 1000, config)
        assert path["frame"].to_list() == list(expected)
        assert path["state"].to_list() == [state for state, _, _ in expected.values()]
        for name, column in (("x", 1), ("y", 2)):
            wanted = pl.Series([row[column] for row in expected.values()], dtype=pl.Float64)
            assert path[name].is_null().to_list() == wanted.is_null().to_list()
            assert path[name].drop_nulls().to_list() == pytest.approx(wanted.drop_nulls().to_list(), rel=1e-5)
        states |= set(path["state"])
    assert states == {"detected", "inferred", "unavailable"}


def test_blobs_carry_the_ball_across_a_hole_too_long_to_fill():
    from scout_amador.tracking.ball_path import best_path

    seen = moving_ball([*range(8), *range(16, 24)])
    blobs = candidates(*[(f, 100.0 + 30 * f, 500.0, 0.3, "motion") for f in range(8, 16)])
    frames, config = looks([f / 10 for f in range(24)]), load_config().ball_path
    assert best_path(frames, seen, 1000, config)["state"][8:16].to_list() == ["unavailable"] * 8

    path = best_path(frames, pl.concat([seen, blobs]), 1000, config)

    hole = path[8:16]
    assert path["x"].to_list() == [100.0 + 30 * f for f in range(24)]
    assert hole["state"].to_list() == ["inferred"] * 8
    assert hole["source"].to_list() == ["motion"] * 8
    assert hole.select("score", "size").null_count().row(0) == (8, 8)
    assert path["state"].to_list().count("detected") == 16


def test_the_score_of_a_blob_changes_nothing():
    from scout_amador.tracking.ball_path import best_path

    # The brightest blobs go the wrong way, and weak ones follow the ball.
    good = [(f, 100.0 + 30 * f, 500.0, 0.05, "motion") for f in range(8, 16)]
    bad = [(f, 310.0 - 30 * (f - 7), 500.0, 0.09, "motion") for f in range(8, 16)]
    df = pl.concat([moving_ball([*range(8), *range(16, 24)]), candidates(*good, *bad)])
    brighter = df.with_columns(
        score=pl.when(pl.col("source") == "motion").then(pl.col("score") * 10).otherwise("score")
    )
    frames, config = looks([f / 10 for f in range(24)]), load_config().ball_path

    path = best_path(frames, df, 1000, config)

    assert path["x"].to_list() == [100.0 + 30 * f for f in range(24)]
    assert path.equals(best_path(frames, brighter, 1000, config))


def test_the_detector_wins_over_a_bright_blob_in_the_same_frame():
    from scout_amador.tracking.ball_path import best_path

    blobs = candidates(*[(f, 100.0 + 30 * f, 500.0, 1.0, "motion") for f in range(10)])
    df = pl.concat([blobs, moving_ball(range(10), score=0.1)])
    path = best_path(looks([f / 10 for f in range(10)]), df, 1000, load_config().ball_path)
    assert path["source"].to_list() == ["detector"] * 10
    assert path["state"].to_list() == ["detected"] * 10


@pytest.mark.parametrize(("frames", "worth"), [(5, 0.05), (200, 0)], ids=["a few blobs", "worth nothing"])
def test_blobs_alone_that_are_not_worth_a_start_give_no_ball(frames, worth):
    from scout_amador.tracking.ball_path import best_path

    config = load_config({"ball_path": {"motion_worth": worth}}).ball_path
    df = candidates(*[(f, 100.0, 500.0, 1.0, "motion") for f in range(frames)])
    path = best_path(looks([f / 10 for f in range(frames)]), df, 1000, config)
    assert path["state"].to_list() == ["unavailable"] * frames
