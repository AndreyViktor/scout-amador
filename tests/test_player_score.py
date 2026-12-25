"""Scoring tracking and linking against the list of who is who (T214)."""

import pytest

from scout_amador.core.schemas import table

FPS = 10.0
SAME_BOX_IOU = 0.5
MIN_STRETCH_S = 0.5


def _boxes(tracklet: int, first: int, last: int, x1: int) -> list[dict]:
    """Boxes 20 wide and 40 high, one per frame from first to last, both included."""
    return [
        {
            "frame": frame,
            "time_s": frame / FPS,
            "tracklet_id": tracklet,
            "det_id": tracklet * 1000 + frame,
            "x1": float(x1),
            "y1": 100.0,
            "x2": float(x1 + 20),
            "y2": 140.0,
            "foot_x": float(x1 + 10),
            "foot_y": 140.0,
            "score": 0.9,
            "state": "inferred",
        }
        for frame in range(first, last + 1)
    ]


def _hand_example():
    """The first example of the plan: a run, its list (the same run), and the players of its tracklets."""
    boxes = (
        _boxes(1, 0, 19, 100)
        + _boxes(1, 20, 39, 200)
        + _boxes(2, 0, 19, 200)
        + _boxes(3, 22, 39, 100)
        + _boxes(4, 0, 9, 300)
        + _boxes(5, 12, 39, 300)
        + _boxes(6, 0, 39, 400)
    )
    run = table("tracklets", boxes)
    who = {
        1: [(0, "ana"), (20, "bia")],
        2: [(0, "bia")],
        3: [(22, "ana")],
        4: [(0, "caio")],
        5: [(12, "caio")],
    }
    players = {1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 6}
    return run, players, who


def test_players_are_scored_on_the_hand_example():
    from scout_amador.evaluation.players import score_players

    run, players, who = _hand_example()
    score = score_players(
        tracklets=run,
        players=players,
        listed=run,
        who=who,
        fps=FPS,
        same_box_iou=SAME_BOX_IOU,
        min_stretch_s=MIN_STRETCH_S,
    )

    assert score["people_listed"] == 3
    assert score["people"] == 3
    assert score["tracklets"] == 6
    assert score["players"] == 4
    assert score["tracklets_per_person"] == pytest.approx(6 / 3)
    assert score["players_per_person"] == pytest.approx(5 / 3)
    assert score["list_found"] == pytest.approx(1.0)
    assert score["named"] == pytest.approx(116 / 156)

    (change,) = score["changes"]
    assert change["tracklet"] == 1
    assert change["time_s"] == pytest.approx(2.0)

    assert score["joins"] == {"right": 1, "wrong": 1, "unjudged": 0}
    (wrong,) = score["wrong_joins"]
    assert (wrong["from_tracklet"], wrong["to_tracklet"]) == (2, 3)
    assert wrong["end_s"] == pytest.approx(1.9)
    assert wrong["start_s"] == pytest.approx(2.2)
