import math

import pytest

from scout_amador.core.schemas import table
from scout_amador.events.possession import BallVisibility, possession_by_frame, possession_segments
from scout_amador.events.rules import candidate_events

FPS = 10.0


def by_frame(holders: list[int | None], hidden: set[int] = frozenset()):
    return table(
        "possession_frames",
        [
            {"frame": f, "time_s": f / FPS, "tracklet_id": h, "ball_visible": f not in hidden}
            for f, h in enumerate(holders)
        ],
    )


def segments(holders, config, teams=None):
    df = possession_segments(by_frame(holders), teams or {}, FPS, config.possession)
    return [
        (s["tracklet_id"], round(s["start_s"], 2), round(s["end_s"], 2), s["frames"]) for s in df.to_dicts()
    ]


def test_a_short_loss_does_not_split_possession(config):
    assert segments([1] * 4 + [None] * 3 + [1] * 4, config) == [(1, 0.0, 1.0, 8)]


def test_one_frame_touches_are_not_possession(config):
    assert segments([1] * 5 + [2] + [1] * 5, config) == [(1, 0.0, 1.0, 10)]


def test_a_long_loss_splits_possession(config):
    assert segments([1] * 3 + [None] * 15 + [1] * 3, config) == [(1, 0.0, 0.2, 3), (1, 1.8, 2.0, 3)]


def _player(tid, foot_x, frame=0):
    box = {"x1": foot_x - 20, "y1": 100, "x2": foot_x + 20, "y2": 200}
    place = {"foot_x": foot_x, "foot_y": 200, "score": 0.9, "state": "detected"}
    return {"frame": frame, "time_s": frame / FPS, "tracklet_id": tid, "det_id": tid, **box, **place}


def _ball(x, y):
    found = {"score": 0.5, "source": "detector", "state": "detected"} if x is not None else {}
    return table("ball", [{"frame": 0, "time_s": 0.0, "x": x, "y": y, **found}])


@pytest.mark.parametrize(
    ("ball", "holder"),
    [
        ((150, 200), 1),  # 50 px from player 1, 100 px tall
        ((180, 200), 2),  # nearer to player 2
        ((390, 200), None),  # more than 0.6 heights from both
        ((100, 110), 1),  # at the hands of player 1, inside their box
        ((None, None), None),
    ],
)
def test_the_nearest_feet_have_the_ball(ball, holder, config):
    players = table("tracklets", [_player(1, 100), _player(2, 220)])
    out = possession_by_frame(players, _ball(*ball), config.possession).row(0, named=True)
    assert out["tracklet_id"] == holder
    assert out["ball_visible"] == (ball[0] is not None)


def test_a_filled_position_gives_nobody_the_ball(config):
    at_the_feet = {"frame": 0, "time_s": 0.0, "x": 100, "y": 200, "state": "inferred"}
    players = table("tracklets", [_player(1, 100)])
    out = possession_by_frame(players, table("ball", [at_the_feet]), config.possession).row(0, named=True)
    assert (out["tracklet_id"], out["ball_visible"]) == (None, False)


def test_visibility_matches_a_direct_count():
    df = by_frame([None] * 30, hidden={4, 5, 6, 20})
    v = BallVisibility(df)
    for a, b in ((0.3, 0.7), (0.35, 0.72), (0.0, 2.9), (1.0, 1.1), (2.0, 2.0)):
        inside = [seen for _, t, _, seen in df.iter_rows() if a < t < b]
        assert math.isclose(v.between(a, b), sum(inside) / len(inside) if inside else 1.0)


def events(holders, teams, config, hidden=frozenset()):
    frames = by_frame(holders, hidden)
    found = possession_segments(frames, teams, FPS, config.possession)
    return candidate_events(found, frames, config.events).to_dicts()


def test_event_kinds_follow_the_teams(config):
    teams = {1: "red", 2: "red", 3: "blue"}
    found = events([1] * 5 + [None] * 3 + [2] * 5 + [3] * 5 + [4] * 5, teams, config)
    assert [e["type"] for e in found] == ["pass_candidate", "turnover_candidate", "possession_change"]
    assert [e["confidence"] for e in found] == ["medium", "medium", "low"]
    assert found[2]["flags"] == "team_unknown"
    assert found[2]["to_team"] == "uncertain"


def test_long_unseen_gaps_are_flagged(config):
    found = events([1] * 5 + [None] * 40 + [2] * 5, {1: "red", 2: "red"}, config, hidden=set(range(5, 45)))
    assert found[0]["flags"] == "long_gap;ball_not_visible"
    assert found[0]["confidence"] == "low"


def test_no_possession_means_no_events(config):
    assert events([None] * 10, {}, config) == []
