import numpy as np
import polars as pl

from scout_amador.core.config import load_config
from scout_amador.core.types import State
from scout_amador.detection.base import Detections
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table


class Scene:
    """People standing still, as boxes 30 by 80 px with their feet at y=180.

    Frames 0 to 9 show the people at `early`, frames 14 to 24 those at `late`, and nobody shows in 10 to 13.
    Frame n has brightness 10 * n in the corner, as in conftest's video.
    """

    def __init__(self, early: list[float], late: list[float]):
        self.early, self.late = early, late

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        xs = self.early if n < 10 else self.late if n >= 14 else []
        boxes = np.array([[x - 15.0, 100.0, x + 15.0, 180.0] for x in xs]).reshape(-1, 4)
        count = len(xs)
        return Detections(boxes, np.full(count, 0.9), np.ones(count, bool), np.zeros(count, bool))

    def describe(self):
        return {"model": "scene"}


def run_scene(video, tmp_path, monkeypatch, early, late):
    """Run every default stage on the scene, and return the folder of each stage's last run."""
    monkeypatch.setattr(detect, "make_detector", lambda *a: Scene(early, late))
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    return latest_runs(game)


def tracklets_in(runs, frames):
    """The tracklet ids seen in the given frames, from the saved tracklets table."""
    tracklets = read_table(runs["players"], "tracklets")
    return tracklets.filter(frames)["tracklet_id"].unique().sort().to_list()


def numbers(runs):
    """Each tracklet's player number and state, from the saved tracklet_players table."""
    players = read_table(runs["linking"], "tracklet_players")
    return {t: (p, s) for t, p, s in players.select("tracklet_id", "player_id", "state").iter_rows()}


def test_a_player_who_leaves_and_comes_back_nearby_keeps_the_first_number(video, tmp_path, monkeypatch):
    runs = run_scene(video, tmp_path, monkeypatch, early=[100.0], late=[140.0])
    assert "linking" in runs
    [before] = tracklets_in(runs, pl.col("frame") < 10)
    [after] = tracklets_in(runs, pl.col("frame") > 13)
    assert before != after
    assert numbers(runs) == {before: (before, State.INFERRED.value), after: (before, State.INFERRED.value)}


def test_two_people_at_the_same_distance_keep_their_own_numbers(video, tmp_path, monkeypatch):
    runs = run_scene(video, tmp_path, monkeypatch, early=[100.0], late=[50.0, 150.0])
    assert "linking" in runs
    [before] = tracklets_in(runs, pl.col("frame") < 10)
    later = tracklets_in(runs, pl.col("frame") > 13)
    assert len(later) == 2
    expected = {t: (t, State.UNAVAILABLE.value) for t in [before, *later]}
    assert numbers(runs) == expected
