import numpy as np
import polars as pl
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.schemas import table
from scout_amador.detection.base import Detections
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.tracking.ball import filter_candidates, strongest_candidate


def candidates(*rows):
    names = ("frame", "x", "y", "score", "source")
    return table("ball_candidates", [{"time_s": r[0] / 10, **dict(zip(names, r, strict=True))} for r in rows])


def run(df: pl.DataFrame, frames: int = 20, polygon=None, **ball) -> pl.DataFrame:
    return filter_candidates(df, frames, 1000, load_config({"ball": ball}).ball, polygon, 0.08)


def test_ceiling_light_is_dropped_even_when_it_scores_higher_than_the_ball():
    # On tabela the prototype took a fixture for the ball.
    light = [(f, 500.0 + f % 2, 40.0, 0.9, "detector") for f in range(20)]
    ball = [(f, 100.0 + 30 * f, 600.0, 0.3, "detector") for f in range(20)]
    kept = run(candidates(*light, *ball))
    assert len(kept) == 20
    assert kept["y"].unique().to_list() == [600.0]


def test_only_chosen_sources_and_scores_are_used():
    df = candidates(
        (0, 10, 500, 0.5, "motion"), (0, 200, 500, 0.05, "detector"), (0, 400, 500, 0.2, "detector")
    )
    assert run(df)["x"].to_list() == [400]
    assert run(df, sources=["detector", "motion"])["x"].to_list() == [10, 400]


def test_off_pitch_candidates_are_dropped_but_a_high_ball_is_kept():
    pitch = [(0, 400), (1000, 400), (1000, 900), (0, 900)]
    df = candidates((0, 500, 330, 0.5, "detector"), (1, 500, 300, 0.5, "detector"))
    assert run(df, polygon=pitch)["frame"].to_list() == [0]


def test_the_cap_keeps_the_strongest():
    df = candidates(*[(0, 50.0 * i, 500, 0.1 + i / 20, "detector") for i in range(5)])
    assert run(df, max_candidates=2)["x"].to_list() == [200, 150]


def test_motion_blobs_do_not_push_out_the_detectors_candidates():
    # Each source has its own cap, so three brighter blobs leave the two detector candidates in place.
    df = candidates(
        (0, 10, 500, 0.9, "motion"),
        (0, 60, 500, 0.8, "motion"),
        (0, 110, 500, 0.7, "motion"),
        (0, 300, 500, 0.12, "detector"),
        (0, 400, 500, 0.11, "detector"),
    )
    kept = run(df, sources=["detector", "motion"], max_candidates=2)
    assert sorted(kept.filter(pl.col("source") == "detector")["x"].to_list()) == [300, 400]
    assert sorted(kept.filter(pl.col("source") == "motion")["x"].to_list()) == [10, 60]


def test_the_minimum_score_is_for_the_detector_only():
    df = candidates((0, 10, 500, 0.02, "motion"), (0, 200, 500, 0.02, "detector"))
    assert run(df, sources=["detector", "motion"], min_score=0.1)["source"].to_list() == ["motion"]


def test_blobs_that_fire_on_a_spot_do_not_drop_a_detector_candidate_that_passes_there():
    blobs = [(f, 300, 500, 0.3, "motion") for f in range(20)]
    ball = [(f, 300, 500, 0.5, "detector") for f in range(8, 10)]
    kept = run(candidates(*blobs, *ball), sources=["detector", "motion"])
    assert kept.select("frame", "source").rows() == [(8, "detector"), (9, "detector")]


def test_only_motion_can_be_chosen():
    df = candidates((0, 10, 500, 0.02, "motion"), (0, 200, 500, 0.9, "detector"))
    assert run(df, sources=["motion"])["x"].to_list() == [10]


def test_no_candidates_at_all():
    assert run(candidates()).is_empty()
    assert run(candidates(), sources=["detector", "motion"]).is_empty()


def test_frames_without_a_ball_say_so():
    frames = table("frames", [{"frame": f, "time_s": f / 10} for f in range(3)])
    df = candidates((1, 10, 20, 0.2, "detector"), (1, 30, 40, 0.6, "detector"))
    ball = strongest_candidate(frames, df)
    assert ball["x"].to_list() == [None, 30, None]
    assert ball["state"].to_list() == ["unavailable", "detected", "unavailable"]


class MissesTwoFrames:
    """Sees the dot of conftest's video on every frame but 4 and 5. Frame n has brightness 10 * n."""

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        if n in (4, 5):
            return Detections(np.zeros((0, 4)), np.zeros(0), np.zeros(0, bool), np.zeros(0, bool))
        x = 60 + 8 * n
        return Detections(
            np.array([[x - 3.0, 117, x + 3.0, 123]]), np.ones(1), np.zeros(1, bool), np.ones(1, bool)
        )

    def describe(self):
        return {"model": "dot-misses"}


def test_a_short_gap_between_two_sightings_is_filled_and_marked_inferred(video, tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "make_detector", lambda *a: MissesTwoFrames())
    game = register(tmp_path / "data", "dot", video, "clip")
    run_pipeline([s for s in DEFAULT_STAGES if s.name in ("detect", "ball")], game, load_config())
    ball = read_table(latest_runs(game)["ball"], "ball")
    assert ball["state"].to_list()[3:7] == ["detected", "inferred", "inferred", "detected"]
    assert ball["x"].to_list()[4:6] == pytest.approx([92.0, 100.0])
    assert ball[4:6].select("score", "size", "source").null_count().row(0) == (2, 2, 2)


def test_a_long_gap_stays_unavailable_in_the_saved_table(video, tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "make_detector", lambda *a: MissesTwoFrames())
    game = register(tmp_path / "data", "dot", video, "clip")
    config = load_config({"ball_path": {"max_gap_s": 0.2}})  # the two missed frames make a gap of 0.3 s
    run_pipeline([s for s in DEFAULT_STAGES if s.name in ("detect", "ball")], game, config)
    ball = read_table(latest_runs(game)["ball"], "ball")
    assert ball["state"].to_list()[3:7] == ["detected", "unavailable", "unavailable", "detected"]
    assert ball["frame"].to_list() == list(range(25))


def test_a_ball_path_setting_redoes_the_ball_and_what_follows_but_not_detection(video, tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "make_detector", lambda *a: MissesTwoFrames())
    game = register(tmp_path / "data", "dot", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    again = run_pipeline(DEFAULT_STAGES, game, load_config({"ball_path": {"max_gap_s": 0.2}}))
    redone = [name for name, r in again.items() if not r.cached]
    assert redone == ["ball", "possession", "events", "review", "report"]
    assert next(s.version for s in DEFAULT_STAGES if s.name == "ball") == 4
