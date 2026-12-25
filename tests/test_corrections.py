import pytest

from scout_amador.core.config import load_config
from scout_amador.core.types import State
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.review import corrections


def place(time_s, x, team):
    """A point of the game: the centre of a person's box at that time, and the team a person gave."""
    return {"time_s": time_s, "x": x, "y": 140.0, "team": team}


def test_a_corrected_event_stays_reviewed_when_the_stages_run_again(video, tmp_path, monkeypatch):
    from test_linking_stage import SceneWithBall

    # One candidate, between the person at x=100 and the one at x=50, with both teams uncertain.
    monkeypatch.setattr(detect, "make_detector", lambda *a: SceneWithBall([100.0], [50.0, 150.0]))
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    [candidate] = read_table(latest_runs(game)["events"], "events").to_dicts()
    assert candidate["state"] == State.INFERRED.value
    assert candidate["time_s"] == pytest.approx(0.9) and candidate["gap_s"] == pytest.approx(0.6)

    # A person says it was a turnover from red to blue. `before` is the candidate as the table has it.
    before = {
        "type": candidate["type"],
        "from": place(0.9, 100.0, candidate["from_team"]),
        "to": place(1.5, 50.0, candidate["to_team"]),
    }
    after = {"type": "turnover", "from": place(0.9, 100.0, "red"), "to": place(1.5, 50.0, "blue")}
    corrections.append(game.corrections_path, "event", [{"before": before, "after": after}])

    run_pipeline(DEFAULT_STAGES, game, load_config())
    [event] = read_table(latest_runs(game)["events"], "events").to_dicts()
    assert (event["type"], event["from_team"], event["to_team"], event["state"]) == (
        "turnover",
        "red",
        "blue",
        State.REVIEWED.value,
    )

    # Settings that leave no candidate at all still keep the person's answer.
    settings = {"possession": {"max_distance": 0.01, "in_box_distance": 0.02}}
    run_pipeline(DEFAULT_STAGES, game, load_config(settings))
    [event] = read_table(latest_runs(game)["events"], "events").to_dicts()
    assert (event["type"], event["state"]) == ("turnover", State.REVIEWED.value)
