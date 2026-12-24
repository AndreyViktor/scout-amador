"""Scoring the engine's possessions against labels: by team, by player, and what is left out."""

import pytest

from scout_amador.core.schemas import table

FPS = 10.0
FRAMES = 120  # 12 s at 10 fps

# Engine: start_s, end_s (its last frame included), tracklet, team, frames.
ENGINE = [
    (0.5, 2.4, 1, "red", 20),
    (2.5, 3.9, 2, "red", 15),
    (5.0, 5.4, 3, "uncertain", 5),
    (5.5, 5.9, 4, "red", 5),
    (6.0, 6.9, 5, "blue", 10),
    (11.2, 11.6, 6, "blue", 5),
]

# Labels: start_s, end_s (end excluded), team, player. Nobody has the ball in the rest.
LABELS = [
    {"start_s": 1.0, "end_s": 3.0, "team": "red", "player": "ana"},
    {"start_s": 3.0, "end_s": 4.0, "team": "red", "player": "bia"},
    {"start_s": 5.0, "end_s": 10.0, "team": "blue", "player": "caio"},
    {"start_s": 11.0, "end_s": 12.0, "team": "unsure", "player": None},
]


def _possessions():
    rows = [
        {"start_s": s, "end_s": e, "tracklet_id": t, "team": team, "frames": n, "state": "inferred"}
        for s, e, t, team, n in ENGINE
    ]
    return table("possessions", rows)


def _by_name(block: dict, name: str) -> dict:
    found = [row for row in block["each"] if row["name"] == name]
    assert len(found) == 1, block
    return found[0]


def test_possession_is_scored_by_team_on_the_hand_example():
    from scout_amador.evaluation.possession import score_possession

    score = score_possession(_possessions(), LABELS, frames=FRAMES, fps=FPS)

    everyone = score["teams"]
    assert everyone["labelled_s"] == pytest.approx(8.0)
    assert everyone["reported_s"] == pytest.approx(5.0)
    assert everyone["right_s"] == pytest.approx(4.0)
    assert everyone["recall"] == pytest.approx(0.5)
    assert everyone["precision"] == pytest.approx(0.8)

    red = _by_name(everyone, "red")
    assert (red["labelled_s"], red["reported_s"], red["right_s"]) == pytest.approx((3.0, 4.0, 3.0))
    assert red["recall"] == pytest.approx(1.0)
    assert red["precision"] == pytest.approx(0.75)

    blue = _by_name(everyone, "blue")
    assert (blue["labelled_s"], blue["reported_s"], blue["right_s"]) == pytest.approx((5.0, 1.0, 1.0))
    assert blue["recall"] == pytest.approx(0.2)
    assert blue["precision"] == pytest.approx(1.0)
