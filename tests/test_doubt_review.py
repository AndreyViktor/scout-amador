"""The page that reviews the doubts: what it is given, what it saves, and what the next run applies."""

from test_corrections import ball_scene  # noqa: F401  one candidate, both teams uncertain

from scout_amador.core.config import load_config
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table


def table_of(game, stage, name):
    return read_table(latest_runs(game)[stage], name).to_dicts()


def test_a_yes_with_its_teams_is_applied_by_the_next_run(ball_scene, tmp_path):  # noqa: F811
    from scout_amador.pipeline.doubt_review import open_doubts

    session = open_doubts(ball_scene, load_config(), tmp_path)
    [event_doubt] = [i for i, d in enumerate(session.doubts) if d["kind"] == "event"]
    session.update([{"doubt": event_doubt, "answer": "yes", "teams": ["red", "blue"]}])

    run_pipeline(DEFAULT_STAGES, ball_scene, load_config())
    [event] = table_of(ball_scene, "events", "events")
    assert (event["type"], event["from_team"], event["to_team"], event["state"]) == (
        "turnover",
        "red",
        "blue",
        "reviewed",
    )
    reviewed = [
        r["team"] for r in table_of(ball_scene, "teams", "tracklet_teams") if r["state"] == "reviewed"
    ]
    assert sorted(reviewed) == ["blue", "red"]
