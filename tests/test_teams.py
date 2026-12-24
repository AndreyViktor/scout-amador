import cv2
import numpy as np
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.schemas import table
from scout_amador.pipeline.teams import assign_teams
from scout_amador.teams.color import TeamVoter, pack, torso_histogram, unpack

BOX = np.array([0, 0, 40, 100])


def player(hue: int, saturation: int = 200, value: int = 180) -> np.ndarray:
    return cv2.cvtColor(np.full((100, 40, 3), (hue, saturation, value), np.uint8), cv2.COLOR_HSV2BGR)


def voter(*names: str) -> TeamVoter:
    return TeamVoter(load_config({"teams": {"names": list(names)}}).teams)


@pytest.mark.parametrize(("hue", "team"), [(2, "red"), (176, "red"), (110, "blue"), (60, None)])
def test_vote_by_hue(hue, team):
    assert voter("red", "blue").vote(torso_histogram(player(hue), BOX)) == team


def test_neon_bibs_from_longer_video_are_yellow():
    # They measure hue 31 to 38; the prototype's range stopped at 35.
    for hue in (31, 35, 38):
        assert voter("blue", "yellow").vote(torso_histogram(player(hue), BOX)) == "yellow"


def test_mixed_colours_give_no_vote():
    image = player(2)
    image[:, 20:] = player(110)[:, 20:]
    assert voter("red", "blue").vote(torso_histogram(image, BOX)) is None


def test_tiny_and_off_screen_players_give_no_vote():
    assert torso_histogram(player(2), np.array([0, 0, 2, 4])) == b""
    assert torso_histogram(player(2), np.array([-90, -90, -50, -10])) == b""
    assert voter("red").vote(b"") is None


def test_histogram_packing_round_trip():
    counts = np.zeros(1296, int)
    counts[[3, 700]] = [12, 70000]
    bins, back = unpack(pack(counts))
    assert bins.tolist() == [3, 700]
    assert back.tolist() == [12, 65535]


def test_mean_colour_counts_every_seen_frame_the_same():
    from scout_amador.teams.color import BINS, mean_colour

    small, large = np.zeros(BINS, int), np.zeros(BINS, int)
    small[3] = 10
    large[[3, 700]] = [300, 900]
    colour = mean_colour([pack(small), b"", None, pack(large)])
    assert colour.shape == (BINS,)
    assert colour[3] == pytest.approx((1 + 0.25) / 2)
    assert colour[700] == pytest.approx(0.75 / 2)
    assert colour.sum() == pytest.approx(1)


def test_mean_colour_of_a_player_never_seen_well_is_unknown():
    from scout_amador.teams.color import mean_colour

    assert mean_colour([b"", None]) is None
    assert mean_colour([]) is None


def test_too_few_votes_leave_the_team_open():
    v = voter("red", "blue")
    assert v.decide({"red": 3}, 10) == "red"
    assert v.decide({"red": 2}, 10) is None
    assert v.decide({"red": 3}, 100) is None
    assert v.decide({}, 10) is None


def _tables(torso: bytes, foot_x: float):
    rows = [
        {"frame": f, "time_s": f / 10, "det_id": f, "x1": 0, "y1": 0, "x2": 40, "y2": 100} for f in range(5)
    ]
    persons = table("persons", [{**r, "score": 0.9, "torso": torso} for r in rows])
    extra = {"tracklet_id": 1, "foot_x": foot_x, "foot_y": 100, "score": 0.9, "state": "detected"}
    return table("tracklets", [{**r, **extra} for r in rows]), persons


def test_keeper_without_a_vest_gets_the_team_of_the_goal_they_defend():
    zone = {"team": "blue", "polygon": [[0, 50], [50, 50], [50, 150], [0, 150]]}
    c = load_config({"teams": {"keeper_zones": [zone]}}).teams
    dark = torso_histogram(player(60, 50, 20), BOX)
    near = assign_teams(*_tables(dark, 20), c).row(0, named=True)
    far = assign_teams(*_tables(dark, 300), c).row(0, named=True)
    assert (near["team"], near["basis"], near["state"]) == ("blue", "keeper_zone", "inferred")
    assert (far["team"], far["basis"], far["state"]) == ("uncertain", "none", "unavailable")
