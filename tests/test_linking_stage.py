import numpy as np
import polars as pl

from scout_amador.core.config import load_config
from scout_amador.core.schemas import SCHEMAS
from scout_amador.core.types import State
from scout_amador.detection.base import Detections
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.storage.workspace import Workspace


class Scene:
    """People standing still, as boxes 30 by 80 px with their feet at y=180.

    Frames 0 to 9 show the people at `early`, frames 14 to 24 those at `late`, and nobody shows in 10 to 13.
    Frame n has brightness 10 * n in the corner, as in conftest's video.
    """

    def __init__(self, early: list[float], late: list[float]):
        self.early, self.late = early, late

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        return self.people(self.early if n < 10 else self.late if n >= 14 else [])

    def people(self, xs):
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


def id_switches(runs):
    queue = read_table(runs["review"], "review_queue").filter(kind="id_switch")
    return sorted(queue.select("tracklets", "time_s", "end_s").iter_rows())


def test_a_join_leaves_nothing_to_review(video, tmp_path, monkeypatch):
    runs = run_scene(video, tmp_path, monkeypatch, early=[100.0], late=[140.0])
    assert read_table(runs["linking"], "link_doubts").is_empty()
    assert id_switches(runs) == []


def test_both_sides_of_a_tie_go_to_the_review_queue_with_their_times(video, tmp_path, monkeypatch):
    runs = run_scene(video, tmp_path, monkeypatch, early=[100.0], late=[50.0, 150.0])
    [before] = tracklets_in(runs, pl.col("frame") < 10)
    later = tracklets_in(runs, pl.col("frame") > 13)
    tracklets = read_table(runs["players"], "tracklets")
    end = tracklets.filter(tracklet_id=before)["time_s"].max()
    expected = [(f"{before}->{t}", end, tracklets.filter(tracklet_id=t)["time_s"].min()) for t in later]
    assert len(expected) == 2 and all(end < start for _, _, start in expected)
    assert id_switches(runs) == sorted(expected)


def test_a_game_with_nobody_in_it_still_runs(video, tmp_path, monkeypatch):
    runs = run_scene(video, tmp_path, monkeypatch, early=[], late=[])
    saved_by = {
        "linking": ("tracklet_players", "link_doubts"),
        "possession": ("possessions",),
        "events": ("events",),
    }
    for stage, name in ((s, n) for s, names in saved_by.items() for n in names):
        saved = read_table(runs[stage], name)
        assert saved.is_empty() and saved.columns == list(SCHEMAS[name])
    assert "report" in runs


def test_the_overlay_gets_the_player_of_each_tracklet(video, tmp_path, monkeypatch):
    from scout_amador.pipeline import overlay

    class NoVideo:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def write(self, image):
            pass

    runs = run_scene(video, tmp_path, monkeypatch, early=[100.0], late=[140.0])
    drawn = set()

    def keep(image, time_s, players, *rest):
        drawn.update((p["tracklet_id"], p["player_id"]) for p in players)

    monkeypatch.setattr(overlay, "H264Writer", NoVideo)
    monkeypatch.setattr(overlay, "draw", keep)
    game = Workspace.open(tmp_path / "data", "scene")
    overlay.render_overlay(game, load_config(), tmp_path / "out.mp4")
    [before], [after] = (tracklets_in(runs, f) for f in (pl.col("frame") < 10, pl.col("frame") > 13))
    assert drawn == {(before, before), (after, before)}


def test_a_linking_setting_redoes_linking_and_what_reads_it_only(video, tmp_path, monkeypatch):
    run_scene(video, tmp_path, monkeypatch, early=[100.0], late=[140.0])
    game = Workspace.open(tmp_path / "data", "scene")
    done = run_pipeline(DEFAULT_STAGES, game, load_config({"linking": {"tie_margin": 0.3}}))
    assert [n for n, r in done.items() if not r.cached] == [
        "linking",
        "possession",
        "events",
        "review",
        "report",
    ]


class SceneWithBall(Scene):
    """The scene, and a ball 8 px wide at the feet: 12 px right in even frames, left in odd ones.

    The ball shows only while the person does, so the person keeps the ball across the gap, then gets it back.
    With several people it is at the feet of the first.
    Frames before `leave` are early, and those from `back` on are late.
    """

    def __init__(self, early: list[float], late: list[float], leave: int = 10, back: int = 14):
        super().__init__(early, late)
        self.leave, self.back = leave, back

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        xs = self.early if n < self.leave else self.late if n >= self.back else []
        found = self.people(xs)
        centres = [x + (12.0 if n % 2 == 0 else -12.0) for x in xs[:1]]
        ball_boxes = np.array([[c - 4.0, 172.0, c + 4.0, 180.0] for c in centres]).reshape(-1, 4)
        count = len(centres)
        boxes = np.vstack([found.xyxy, ball_boxes])
        score = np.concatenate([found.score, np.full(count, 0.6)])
        is_person = np.concatenate([found.is_person, np.zeros(count, bool)])
        is_ball = np.concatenate([found.is_ball, np.ones(count, bool)])
        return Detections(boxes, score, is_person, is_ball)


def test_a_player_who_keeps_the_ball_across_a_join_makes_no_event(video, tmp_path, monkeypatch):
    monkeypatch.setattr(detect, "make_detector", lambda *a: SceneWithBall([100.0], [140.0]))
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    runs = latest_runs(game)
    [before] = tracklets_in(runs, pl.col("frame") < 10)
    [after] = tracklets_in(runs, pl.col("frame") > 13)
    assert numbers(runs)[after] == (before, State.INFERRED.value)
    assert not read_table(runs["possession"], "possessions").is_empty()
    assert read_table(runs["events"], "events").is_empty()
    assert read_table(runs["review"], "review_queue").filter(kind="event").is_empty()


def run_ball_scene(video, tmp_path, monkeypatch, scene):
    monkeypatch.setattr(detect, "make_detector", lambda *a: scene)
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    return latest_runs(game)


def held_by(runs, tracklet):
    """The times when that tracklet has the ball."""
    return read_table(runs["possession"], "possession_frames").filter(tracklet_id=tracklet)["time_s"]


def test_a_join_makes_one_possession_from_the_first_tracklet_to_the_second(video, tmp_path, monkeypatch):
    runs = run_ball_scene(video, tmp_path, monkeypatch, SceneWithBall([100.0], [140.0]))
    [before], [after] = (tracklets_in(runs, f) for f in (pl.col("frame") < 10, pl.col("frame") > 13))
    first, second = held_by(runs, before), held_by(runs, after)
    [row] = read_table(runs["possession"], "possessions").to_dicts()
    assert (row["player_id"], row["start_s"], row["end_s"]) == (before, first.min(), second.max())
    assert row["frames"] == len(first) + len(second)


def test_a_joined_player_with_two_possessions_makes_no_event(video, tmp_path, monkeypatch):
    # The gap is longer than possession.merge_gap_s, but short enough for linking.
    runs = run_ball_scene(video, tmp_path, monkeypatch, SceneWithBall([100.0], [140.0], leave=7, back=19))
    held = read_table(runs["possession"], "possessions")
    assert len(held) == 2 and held["player_id"].n_unique() == 1
    assert len(numbers(runs)) == 2
    assert read_table(runs["events"], "events").is_empty()


def test_a_doubt_is_not_a_join_so_the_change_is_still_an_event(video, tmp_path, monkeypatch):
    runs = run_ball_scene(video, tmp_path, monkeypatch, SceneWithBall([100.0], [50.0, 150.0]))
    [before] = tracklets_in(runs, pl.col("frame") < 10)
    [after] = [t for t in tracklets_in(runs, pl.col("frame") > 13) if len(held_by(runs, t))]
    [event] = read_table(runs["events"], "events").to_dicts()
    assert (event["from_player"], event["to_player"]) == (before, after) and before != after
    [item] = read_table(runs["review"], "review_queue").filter(kind="event").to_dicts()
    assert item["tracklets"] == f"P{before}->P{after}"
