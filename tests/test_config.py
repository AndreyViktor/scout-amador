import pytest

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError


def test_defaults_load():
    assert load_config().teams.names == ["red", "blue"]


def test_later_overrides_win_and_keep_their_neighbours(tmp_path):
    game = tmp_path / "config.yaml"
    game.write_text("teams:\n  names: [blue, yellow]\n")
    c = load_config(game, {"teams": {"min_votes": 7}})
    assert c.teams.names == ["blue", "yellow"]
    assert c.teams.min_votes == 7


@pytest.mark.parametrize(
    "bad",
    [
        {"teams": {"names": ["purple"]}},
        {"teams": {"nmes": ["red"]}},
        {"detect": {"crop_top": 1.5}},
        {"ball_path": {"max_speed": 0}},
        {"ball_path": {"motion_worth": -0.01}},
        {"linking": {"tie_margin": -0.1}},
        {"speed": {"batches": []}},
        {"speed": {"batches": [1, 0]}},
        {"speed": {"seconds": 0}},
        {"teams": {"keeper_zones": [{"team": "green", "polygon": [[0, 0], [1, 0], [1, 1]]}]}},
    ],
)
def test_wrong_settings_are_refused(bad):
    with pytest.raises(ScoutError):
        load_config(bad)
