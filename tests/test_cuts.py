import cv2
import numpy as np
import polars as pl
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.core.types import State
from scout_amador.detection.base import Detections
from scout_amador.pipeline import detect, overlay
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table


def boxes(tracklet_id, frames):
    # One box per frame, at 10 looks a second. The det_id is the frame, so the votes below can name frames.
    return [
        {
            "frame": f,
            "time_s": f / 10,
            "tracklet_id": tracklet_id,
            "det_id": f,
            "x1": 80.0,
            "y1": 200.0,
            "x2": 120.0,
            "y2": 300.0,
            "foot_x": 100.0,
            "foot_y": 300.0,
            "score": 0.9,
            "state": State.DETECTED.value,
        }
        for f in frames
    ]


def votes(*runs):
    # Each run is (frames, team): every frame in it gets a vote for that team.
    return {f: team for frames, team in runs for f in frames}


def test_a_tracklet_is_cut_where_the_shirt_changes_colour_for_good():
    # Imported inside the test: the module does not exist yet, and pytest should name this test.
    from scout_amador.tracking.cuts import cut_tracklets

    # The hand example of T216: at 10 looks a second, each side of a cut needs 5 votes.
    # 1 turns from red to blue for good at frame 20. 2 is blue for only 5 frames. 7 stays red.
    tracklets = table(
        "tracklets",
        boxes(1, range(0, 40)) + boxes(2, range(100, 145)) + boxes(7, range(200, 240)),
    )
    team_votes = votes(
        (range(0, 20), "red"),
        (range(20, 40), "blue"),
        (range(100, 120), "red"),
        (range(120, 125), "blue"),
        (range(125, 145), "red"),
        (range(200, 240), "red"),
    )

    result, cuts = cut_tracklets(tracklets, team_votes, 10, load_config().cuts)

    # Only tracklet 1 is cut. Its second part is the first number above every old one, 8.
    assert cuts.rows(named=True) == [{"time_s": 2.0, "from_tracklet": 1, "to_tracklet": 8}]
    number_of_frame = dict(zip(result["frame"].to_list(), result["tracklet_id"].to_list(), strict=True))
    assert number_of_frame[19] == 1
    assert number_of_frame[20] == 8
    assert number_of_frame[124] == 2
    assert number_of_frame[200] == 7


def cut(runs, fps=10, **settings):
    """Cut one tracklet, 1, written as runs of (team or None, number of frames). Gives the cuts' frames."""
    from scout_amador.tracking.cuts import cut_tracklets

    teams = [team for team, count in runs for _ in range(count)]
    tracklets = table("tracklets", boxes(1, range(len(teams))))
    config = load_config({"cuts": settings}).cuts
    result, cuts = cut_tracklets(tracklets, dict(enumerate(teams)), fps, config)
    starts = result.group_by("tracklet_id").agg(pl.col("frame").min()).sort("frame")["frame"].to_list()
    assert cuts["time_s"].to_list() == [f / 10 for f in starts[1:]]
    return starts[1:]


R, B, G = "red", "blue", "green"


@pytest.mark.parametrize(
    ("runs", "frames"),
    [
        ([(R, 20), (B, 5)], [20]),
        ([(R, 10), (None, 5), (B, 10)], [15]),
        ([(R, 10), (B, 20), (R, 10)], [10, 30]),
        ([(R, 20), (B, 3), (R, 2)], [20]),  # a difference of exactly 0.6
        ([(R, 10), (B, 10), (G, 10)], [10, 20]),
        ([(R, 4), (B, 7), (R, 5)], [5, 11]),  # at 11 first, then before it, where a side needs 5 votes
        ([(R, 5), (B, 5)] * 2, [5]),  # 5 and 15 change as much: the earliest
        ([(R, 20), (B, 2)], []),
        ([(R, 20), (B, 2), (R, 3)], []),
        ([(R, 1), (B, 1)] * 20, []),
        ([(R, 5), (B, 4)], []),  # too few votes
        ([(None, 20)], []),
        ([(R, 40)], []),
        ([(R, 10), (B, 10), (R, 10)], []),  # a known limit: no split differs by 0.6
        ([], []),
    ],
)
def test_where_a_tracklet_is_cut(runs, frames):
    assert cut(runs) == frames


def test_the_least_votes_are_a_time_not_a_number_of_frames():
    runs = [(R, 20), (B, 5)]
    assert cut(runs, fps=10) == [20]
    assert cut(runs, fps=20) == []
    assert cut(runs, fps=20, min_colour_s=0.25) == [20]
    # 7 votes, though 0.28 * 25 is a hair above 7 in floats.
    assert cut([(R, 20), (B, 7)], fps=25, min_colour_s=0.28) == [20]


def test_the_least_change_is_a_setting():
    runs = [(R, 20), (B, 3), (R, 2)]
    assert cut(runs, min_change=0.61) == []
    # However small the time, a side needs a vote.
    assert cut([(R, 20), (B, 1)], min_colour_s=0.001) == [20]


@pytest.mark.parametrize(
    "bad", [{"min_change": 0}, {"min_change": 1.1}, {"min_colour_s": 0}, {"min_colour_s": float("inf")}]
)
def test_the_settings_are_checked(bad):
    with pytest.raises(ScoutError, match=next(iter(bad))):
        load_config({"cuts": bad})


def test_a_cut_only_renumbers():
    from scout_amador.tracking.cuts import cut_tracklets

    # 4 is cut twice and 9 once. 9 has a hole, and boxes missing from the votes.
    tracklets = table("tracklets", boxes(4, range(0, 40)) + boxes(9, [*range(100, 112), *range(120, 130)]))
    team_votes = votes(
        (range(0, 10), R), (range(10, 30), B), (range(30, 40), R), (range(100, 110), R), (range(120, 130), B)
    )
    config = load_config().cuts
    result, cuts = cut_tracklets(tracklets, team_votes, 10, config)

    assert cuts.rows() == [(1.0, 4, 10), (3.0, 10, 11), (12.0, 9, 12)]
    assert result.drop("tracklet_id").equals(tracklets.sort("frame").drop("tracklet_id"))
    spans = result.group_by("tracklet_id").agg(first=pl.col("frame").min(), last=pl.col("frame").max())
    assert sorted(spans.rows()) == [(4, 0, 9), (9, 100, 111), (10, 10, 29), (11, 30, 39), (12, 120, 129)]

    shuffled = cut_tracklets(tracklets.sample(fraction=1, shuffle=True, seed=1), team_votes, 10, config)
    assert shuffled[0].equals(result) and shuffled[1].equals(cuts)


def test_without_tracklets_both_tables_are_empty():
    from scout_amador.tracking.cuts import cut_tracklets

    result, cuts = cut_tracklets(table("tracklets"), {}, 10, load_config().cuts)
    assert result.equals(table("tracklets")) and cuts.equals(table("cuts"))


def shirts(tmp_path, monkeypatch, fps, red, blue):
    """A clip with one still person. The picture is red for `red` frames, then blue for `blue`."""

    def still_person(rgb):
        box = np.array([[100.0, 80.0, 130.0, 160.0]])
        return Detections(box, np.array([0.9]), np.array([True]), np.array([False]))

    still_person.describe = lambda: {"model": "fake"}
    path = tmp_path / "shirts.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (320, 240))
    for n in range(red + blue):
        writer.write(np.full((240, 320, 3), (0, 0, 220) if n < red else (220, 0, 0), np.uint8))
    writer.release()
    monkeypatch.setattr(detect, "make_detector", lambda *a: still_person)
    return register(tmp_path / "data", "shirts", path, "clip")


@pytest.fixture
def two_shirts(tmp_path, monkeypatch):
    """25 frames at 10 fps, blue from frame 12."""
    return shirts(tmp_path, monkeypatch, 10.0, 12, 13)


def redone(game, **settings):
    done = run_pipeline(DEFAULT_STAGES, game, load_config(settings))
    return [n for n, r in done.items() if not r.cached]


def test_each_part_has_its_own_team_and_player(two_shirts, tmp_path, monkeypatch):
    redone(two_shirts)
    runs = latest_runs(two_shirts)
    [old] = read_table(runs["players"], "tracklets")["tracklet_id"].unique()
    [(time_s, before, after)] = read_table(runs["cuts"], "cuts").rows()
    assert (time_s, before, after) == (pytest.approx(1.2), old, old + 1)
    assert set(read_table(runs["cuts"], "tracklets")["tracklet_id"]) == {before, after}
    teams = read_table(runs["teams"], "tracklet_teams").select("tracklet_id", "team")
    assert dict(teams.iter_rows()) == {before: "red", after: "blue"}
    players = read_table(runs["linking"], "tracklet_players").select("tracklet_id", "player_id")
    assert dict(players.iter_rows()) == {before: before, after: after}

    drawn = {}

    class NoVideo:
        def __init__(self, *a):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def write(self, image):
            pass

    def keep(image, time_s, people, *rest):
        drawn.update({round(time_s * 10): p["tracklet_id"] for p in people})

    monkeypatch.setattr(overlay, "H264Writer", NoVideo)
    monkeypatch.setattr(overlay, "draw", keep)
    overlay.render_overlay(two_shirts, load_config(), tmp_path / "out.mp4")
    assert (drawn[11], drawn[12]) == (before, after)


def test_linking_does_not_join_the_two_parts_of_a_cut_again(two_shirts):
    # Both parts are uncertain and the colour limit lets them join, so only the cut can keep them apart.
    redone(two_shirts, teams={"min_votes": 1000}, linking={"max_colour_distance": 1})
    runs = latest_runs(two_shirts)
    [(_, before, after)] = read_table(runs["cuts"], "cuts").rows()
    players = dict(
        read_table(runs["linking"], "tracklet_players").select("tracklet_id", "player_id").iter_rows()
    )
    assert players[before] != players[after], "both parts of a cut are one player"


@pytest.mark.parametrize(("blue", "cuts"), [(8, 0), (15, 1)])
def test_the_stage_counts_time_at_the_clips_own_frame_rate(tmp_path, monkeypatch, blue, cuts):
    # Half a second is 15 votes at 30 fps. At 10 fps, 8 would be enough.
    game = shirts(tmp_path, monkeypatch, 30.0, 20, blue)
    redone(game)
    assert len(read_table(latest_runs(game)["cuts"], "cuts")) == cuts


def test_a_colour_setting_redoes_the_cuts_but_not_tracking(two_shirts):
    redone(two_shirts)
    after_teams = ["linking", "possession", "events", "review", "report"]
    assert redone(two_shirts, cuts={"min_change": 0.7}) == ["cuts", "teams", *after_teams]
    colors = load_config().model_dump(mode="json")["teams"]["colors"]
    colors["red"] = [[[0, 100, 60], [10, 255, 255]], [[170, 100, 60], [180, 255, 255]]]
    for teams in ({"min_share": 0.2}, {"min_ratio": 1.6}, {"names": ["red", "green"]}, {"colors": colors}):
        assert redone(two_shirts, teams=teams) == ["cuts", "teams", *after_teams], teams
    assert redone(two_shirts, teams={"min_votes": 4}) == ["teams", *after_teams]
