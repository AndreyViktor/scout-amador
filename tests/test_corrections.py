import json

import numpy as np
import pytest

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.core.types import State
from scout_amador.pipeline import detect
from scout_amador.pipeline.corrections import correct_events, correct_teams, tracklet_at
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
    # The gap is measured again, and what the engine doubted no longer counts.
    assert 0 < candidate["ball_visible_in_gap"] < 1
    assert event["gap_s"] == pytest.approx(candidate["gap_s"])
    assert event["ball_visible_in_gap"] == pytest.approx(candidate["ball_visible_in_gap"])
    assert (event["confidence"], event["flags"]) == ("high", "")

    # Settings that leave no candidate at all still keep the person's answer.
    settings = {"possession": {"max_distance": 0.01, "in_box_distance": 0.02}}
    run_pipeline(DEFAULT_STAGES, game, load_config(settings))
    [event] = read_table(latest_runs(game)["events"], "events").to_dicts()
    assert (event["type"], event["state"]) == ("turnover", State.REVIEWED.value)


def event(kind="turnover", start=0.9, end=1.5, teams=("red", "blue"), xs=(100.0, 50.0)):
    return {"type": kind, "from": place(start, xs[0], teams[0]), "to": place(end, xs[1], teams[1])}


#: The candidate that the scene of `ball_scene` gives.
CANDIDATE = event("possession_change", teams=("uncertain", "uncertain"))


def team_line(time_s, x, after, before="uncertain"):
    return {"time_s": time_s, "x": x, "y": 140.0, "before": before, "after": after}


def table_of(game, stage, name):
    return read_table(latest_runs(game)[stage], name).to_dicts()


def ran(done):
    return [n for n, r in done.items() if not r.cached]


@pytest.fixture
def ball_scene(video, tmp_path, monkeypatch):
    """A game run once, with one candidate from the person at x=100 to the one at x=50, both uncertain."""
    from test_linking_stage import SceneWithBall

    monkeypatch.setattr(detect, "make_detector", lambda *a: SceneWithBall([100.0], [50.0, 150.0]))
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    return game


def test_an_answered_event_leaves_the_queue_and_a_rejected_one_leaves_events(ball_scene):
    def event_items():
        return [i for i in table_of(ball_scene, "review", "review_queue") if i["kind"] == "event"]

    assert len(event_items()) == 1
    corrections.append(ball_scene.corrections_path, "event", [{"before": CANDIDATE, "after": event()}])
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config())
    assert event_items() == []
    assert len(table_of(ball_scene, "events", "events")) == 1

    corrections.append(ball_scene.corrections_path, "event", [{"before": event(), "after": None}])
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config())
    assert event_items() == []
    assert table_of(ball_scene, "events", "events") == []


def test_a_corrected_event_follows_its_people_when_their_numbers_change(ball_scene, monkeypatch):
    from test_linking_stage import SceneWithBall

    from scout_amador.detection.base import Detections

    class OneMorePerson(SceneWithBall):
        """Somebody else is listed first in every frame, so tracking numbers them first."""

        def __call__(self, rgb):
            found, other = super().__call__(rgb), self.people([280.0])
            pairs = (
                (getattr(other, n), getattr(found, n)) for n in ("xyxy", "score", "is_person", "is_ball")
            )
            boxes, score, is_person, is_ball = (np.concatenate(p) for p in pairs)
            score[0] = 0.95
            return Detections(boxes, score, is_person, is_ball)

    corrections.append(ball_scene.corrections_path, "event", [{"before": CANDIDATE, "after": event()}])
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config())
    [first] = table_of(ball_scene, "events", "events")
    monkeypatch.setattr(detect, "make_detector", lambda *a: OneMorePerson([100.0], [50.0, 150.0]))
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config({"detect": {"min_ball_score": 0.06}}))
    [second] = table_of(ball_scene, "events", "events")
    assert (first["from_player"], first["to_player"]) == (0, 1)
    assert (second["from_player"], second["to_player"]) == (1, 2)
    assert (second["type"], second["state"]) == ("turnover", "reviewed")


def test_answers_about_a_joined_player_use_the_player_not_the_tracklet(video, tmp_path, monkeypatch):
    from test_linking_stage import SceneWithBall

    # The person at x=100 comes back at 140 as tracklet 2, which linking joins to player 1.
    monkeypatch.setattr(detect, "make_detector", lambda *a: SceneWithBall([280.0, 100.0], [140.0, 280.0]))
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    linked = {r["tracklet_id"]: r["player_id"] for r in table_of(game, "linking", "tracklet_players")}
    assert linked == {0: 0, 1: 1, 2: 1}
    [found] = table_of(game, "events", "events")
    assert (found["from_player"], found["to_player"]) == (0, 1)

    times = {"start": found["time_s"], "end": found["time_s"] + found["gap_s"], "xs": (280.0, 140.0)}
    before = event("possession_change", teams=("uncertain", "uncertain"), **times)
    after = event("turnover", **times)
    corrections.append(game.corrections_path, "event", [{"before": before, "after": after}])
    run_pipeline(DEFAULT_STAGES, game, load_config())
    [fixed] = table_of(game, "events", "events")
    assert (fixed["from_player"], fixed["to_player"], fixed["state"]) == (0, 1, "reviewed")

    corrections.append(game.corrections_path, "event", [{"before": after, "after": None}])
    run_pipeline(DEFAULT_STAGES, game, load_config())
    assert table_of(game, "events", "events") == []


@pytest.mark.parametrize(
    ("teams", "kind"), [(("red", "red"), "pass_candidate"), (("red", "blue"), "turnover_candidate")]
)
def test_corrected_teams_reach_possession_and_events(ball_scene, teams, kind):
    lines = [team_line(0.9, 100.0, teams[0]), team_line(1.5, 50.0, teams[1])]
    corrections.append(ball_scene.corrections_path, "team", lines)
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config())
    said = [r for r in table_of(ball_scene, "teams", "tracklet_teams") if r["state"] == "reviewed"]
    assert [(r["team"], r["basis"], r["votes"]) for r in said] == [(t, "person", None) for t in teams]
    assert [p["team"] for p in table_of(ball_scene, "possession", "possessions")] == list(teams)
    [found] = table_of(ball_scene, "events", "events")
    assert (found["type"], found["state"]) == (kind, "inferred")


def test_linking_uses_a_corrected_team(video, tmp_path, monkeypatch):
    from test_linking_stage import SceneWithBall

    monkeypatch.setattr(detect, "make_detector", lambda *a: SceneWithBall([100.0], [140.0]))
    game = register(tmp_path / "data", "scene", video, "clip")
    run_pipeline(DEFAULT_STAGES, game, load_config())
    assert {p["player_id"] for p in table_of(game, "linking", "tracklet_players")} == {0}
    corrections.append(
        game.corrections_path, "team", [team_line(0.5, 100.0, "red"), team_line(2.0, 140.0, "blue")]
    )
    run_pipeline(DEFAULT_STAGES, game, load_config())
    assert {p["player_id"] for p in table_of(game, "linking", "tracklet_players")} == {0, 1}


def test_each_kind_of_line_redoes_only_what_depends_on_it(ball_scene):
    def add(kind, line):
        corrections.append(ball_scene.corrections_path, kind, [line])
        return ran(run_pipeline(DEFAULT_STAGES, ball_scene, load_config()))

    assert add("ball_label", {"frame": 1}) == []
    assert add("clip_label", {"file": "a.mp4"}) == []
    assert add("event", {"before": CANDIDATE, "after": event()}) == ["events", "review", "report"]
    after_teams = ["teams", "linking", "possession", "events", "review", "report"]
    assert add("team", team_line(0.9, 100.0, "red")) == after_teams


def test_a_correction_that_finds_nobody_is_said_and_noted(ball_scene):
    corrections.append(ball_scene.corrections_path, "team", [team_line(0.9, 300.0, "red")])
    lost = event(xs=(300.0, 50.0))
    corrections.append(ball_scene.corrections_path, "event", [{"before": lost, "after": lost}])
    said = []
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config(), said.append)
    assert len([s for s in said if s.startswith("corrections: 1 ")]) == 2
    for stage in ("teams", "events"):
        manifest = json.loads((latest_runs(ball_scene)[stage] / "manifest.json").read_text())
        assert manifest["notes"]["corrections"] == {"lines": 1, "unplaced": 1}
    assert {r["team"] for r in table_of(ball_scene, "teams", "tracklet_teams")} == {"uncertain"}
    [found] = table_of(ball_scene, "events", "events")
    assert (found["from_player"], found["to_player"], found["state"]) == (None, 1, "reviewed")


def test_a_bad_line_stops_the_run(ball_scene):
    corrections.append(ball_scene.corrections_path, "team", [team_line(0.9, 100.0, "green")])
    with pytest.raises(ScoutError, match=r"corrections\.jsonl.*unknown team green; known: red, blue"):
        run_pipeline(DEFAULT_STAGES, ball_scene, load_config())


# The functions on small tables.

FRAMES = table("frames", [{"frame": n, "time_s": n / 10} for n in range(100)])


def boxes(*people):
    """Tracklets 0, 1, ... that stand still in every frame, 30 px wide around each x."""
    return table(
        "tracklets",
        [
            {**f, "tracklet_id": i, "x1": x - 15, "x2": x + 15, "y1": 100, "y2": 180}
            for f in FRAMES.iter_rows(named=True)
            for i, x in enumerate(people)
        ],
    )


def spot(time_s, x, y=140.0):
    return corrections.Place(time_s=time_s, x=x, y=y)


def test_a_place_is_the_nearest_box_that_holds_it():
    people = boxes(100.0, 120.0, 300.0)
    assert tracklet_at(people, FRAMES, spot(1.0, 100.0)) == 0
    assert tracklet_at(people, FRAMES, spot(1.0, 112.0)) == 1
    assert tracklet_at(people, FRAMES, spot(1.04, 300.0)) == 2


@pytest.mark.parametrize("where", [spot(1.0, 200.0), spot(1.0, 100.0, 300.0), spot(50.0, 100.0)])
def test_a_place_without_anybody_is_nobody(where):
    assert tracklet_at(boxes(100.0), FRAMES, where) is None


def test_nobody_is_found_in_empty_tables():
    assert tracklet_at(table("tracklets"), FRAMES, spot(1.0, 100.0)) is None
    assert tracklet_at(table("tracklets"), table("frames"), spot(1.0, 100.0)) is None


def corrected_teams(*lines):
    base = {"team": "blue", "votes": 5, "frames": 100, "basis": "colour", "state": "inferred"}
    teams = table("tracklet_teams", [{"tracklet_id": i, **base} for i in range(2)])
    lines = [{"at": "now", "kind": "team", **line} for line in lines]
    said = corrections.read_teams(lines, ["red", "blue"])
    fixed, unplaced = correct_teams(teams, said, boxes(100.0, 300.0), FRAMES)
    return [(r["team"], r["basis"], r["votes"], r["state"]) for r in fixed.to_dicts()], unplaced


def test_the_last_team_said_wins_and_others_stay():
    rows, unplaced = corrected_teams(team_line(1.0, 100.0, "blue"), team_line(5.0, 100.0, "red"))
    assert rows == [("red", "person", None, "reviewed"), ("blue", "colour", 5, "inferred")]
    assert unplaced == 0


def test_a_team_that_cannot_be_told_is_never_reviewed():
    rows, _ = corrected_teams(team_line(1.0, 100.0, "uncertain"))
    assert rows[0] == ("uncertain", "person", None, "unavailable")


def test_a_team_for_nobody_changes_nothing():
    assert corrected_teams(team_line(1.0, 200.0, "red")) == ([("blue", "colour", 5, "inferred")] * 2, 1)


def candidate(start, end, players):
    return {
        "time_s": start,
        "type": "possession_change",
        "from_player": players[0],
        "from_team": "uncertain",
        "to_player": players[1],
        "to_team": "uncertain",
        "gap_s": end - start,
        "ball_visible_in_gap": 1.0,
        "confidence": "low",
        "flags": "team_unknown",
        "state": "inferred",
    }


def corrected_events(candidates, *answers, people=(100.0, 50.0, 300.0)):
    """Rows as (time, type, players, state), after answers given as (before, after)."""
    lines = [{"at": "now", "kind": "event", "before": b, "after": a} for b, a in answers]
    said = corrections.read_events(lines, ["red", "blue"])
    frames = FRAMES.with_columns(tracklet_id=None, ball_visible=True)
    found, _ = correct_events(
        table("events", candidates), said, boxes(*people), {i: i for i in range(len(people))}, frames
    )
    return [
        (e["time_s"], e["type"], (e["from_player"], e["to_player"]), e["state"]) for e in found.to_dicts()
    ]


def test_a_second_correction_replaces_the_first():
    first, second = event(), event("pass", 0.8, 1.6, teams=("red", "red"))
    row = (0.8, "pass", (0, 1), "reviewed")
    made = [candidate(0.9, 1.5, (0, 1))]
    assert corrected_events(made, (CANDIDATE, first), (first, second)) == [row]
    # The same when the second answer was still about the candidate, and in the other order.
    assert corrected_events(made, (CANDIDATE, first), (CANDIDATE, second)) == [row]
    assert corrected_events(made, (CANDIDATE, second), (CANDIDATE, first)) == [
        (0.9, "turnover", (0, 1), "reviewed")
    ]


def test_corrected_then_rejected_is_gone_and_can_come_back():
    made = [candidate(0.9, 1.5, (0, 1))]
    moved = event(start=3.0, end=3.5)
    assert corrected_events(made, (CANDIDATE, moved), (moved, None)) == []
    back = corrected_events(made, (CANDIDATE, None), (CANDIDATE, event()))
    assert back == [(0.9, "turnover", (0, 1), "reviewed")]


def test_an_event_moved_to_other_seconds_still_answers_its_candidate():
    moved = event(start=3.0, end=3.5)
    rows = corrected_events([candidate(0.9, 1.5, (0, 1))], (CANDIDATE, moved))
    assert rows == [(3.0, "turnover", (0, 1), "reviewed")]


@pytest.mark.parametrize(("people", "count"), [((300.0,), 1), ((100.0, 50.0), 0)])
def test_a_rejection_of_people_who_are_not_tracked_is_counted(people, count):
    line = {"at": "now", "kind": "event", "before": CANDIDATE, "after": None}
    said = corrections.read_events([line], ["red", "blue"])
    frames = FRAMES.with_columns(tracklet_id=None, ball_visible=True)
    player_of = {i: i for i in range(len(people))}
    _, unplaced = correct_events(table("events"), said, boxes(*people), player_of, frames)
    assert unplaced == count


def test_neighbouring_reviewed_events_that_overlap_both_stay():
    one, two = event(start=1.0, end=2.0), event(start=1.8, end=2.5)
    assert [r[0] for r in corrected_events([], (two, two), (one, one))] == [1.0, 1.8]


def test_an_accepted_event_answers_what_overlaps_it_but_not_what_touches_it():
    made = [candidate(0.5, 0.9, (2, 0)), candidate(1.0, 1.4, (2, 1)), candidate(1.5, 1.9, (1, 2))]
    rows = corrected_events(made, (CANDIDATE, event()))
    assert [(r[0], r[3]) for r in rows] == [(0.5, "inferred"), (0.9, "reviewed"), (1.5, "inferred")]


def test_a_rejection_answers_only_the_same_two_people():
    made = [candidate(1.0, 1.4, (0, 1)), candidate(1.0, 1.4, (2, 1))]
    assert [r[2] for r in corrected_events(made, (CANDIDATE, None))] == [(2, 1)]


def test_a_person_who_is_not_tracked_is_null():
    assert corrected_events([], (CANDIDATE, event()), people=(100.0,)) == [
        (0.9, "turnover", (0, None), "reviewed")
    ]


def test_an_uncertain_team_goes_with_any_type():
    for kind in ("pass", "turnover", "possession_change"):
        said = event(kind, teams=("red", "uncertain"))
        assert corrected_events([], (CANDIDATE, said))[0][1] == kind


def bad(**change):
    return {**event(), **change}


@pytest.mark.parametrize(
    ("after", "why"),
    [
        (bad(type="goal"), "after.type"),
        (bad(type="turnover_candidate"), "after.type"),
        (event(teams=("red", "green")), "unknown team green"),
        ({"type": "pass", "to": place(1.5, 50.0, "red")}, "after.from"),
        (bad(to={"time_s": 1.5, "x": 50.0, "team": "blue"}), "after.to.y"),
        (event(end=float("nan")), "after.to.time_s"),
        (event(xs=(float("inf"), 50.0)), "after.from.x"),
        (event(xs=("100", 50.0)), "after.from.x"),
        (event(start=-1.0), "after.from.time_s"),
        (event(end=0.9), "must be after"),
        (event("pass"), "can't go from red to blue"),
        (event("turnover", teams=("red", "red")), "can't go from red to red"),
        (bad(player=3), "after.player"),
    ],
)
def test_a_bad_event_line_is_refused_by_its_time(after, why):
    line = {"at": "2026-12-24T10:00:00+00:00", "kind": "event", "before": CANDIDATE, "after": after}
    with pytest.raises(ScoutError) as e:
        corrections.read_events([line], ["red", "blue"])
    assert "corrections.jsonl" in str(e.value) and line["at"] in str(e.value) and why in str(e.value)


@pytest.mark.parametrize("missing", ["before", "after"])
def test_an_event_line_needs_both_sides_of_the_change(missing):
    line = {"at": "now", "kind": "event", "before": CANDIDATE, "after": None}
    del line[missing]
    with pytest.raises(ScoutError, match=missing):
        corrections.read_events([line], ["red", "blue"])


@pytest.mark.parametrize(
    ("change", "why"),
    [({"after": "green"}, "unknown team green"), ({"after": None}, "after"), ({"x": float("nan")}, "x")],
)
def test_a_bad_team_line_is_refused_by_its_time(change, why):
    line = {"at": "10:00", "kind": "team", **team_line(1.0, 100.0, "red"), **change}
    with pytest.raises(ScoutError, match=rf"corrections\.jsonl.*10:00.*{why}"):
        corrections.read_teams([line], ["red", "blue"])


@pytest.mark.parametrize("broken", ['{"at": "now", "ki', "3", "\xff"])
def test_a_broken_line_is_refused_by_its_number_and_the_log_stays(tmp_path, broken):
    log = tmp_path / "corrections.jsonl"
    corrections.append(log, "ball_label", [{"frame": 1}])
    with open(log, "ab") as f:
        f.write(b"\n" + broken.encode("latin-1"))
    saved = log.read_bytes()
    with pytest.raises(ScoutError, match=r"corrections\.jsonl, line 3"):
        corrections.read(log)
    assert log.read_bytes() == saved


def test_blank_lines_are_skipped(tmp_path):
    log = tmp_path / "corrections.jsonl"
    log.write_text('\n{"kind": "team"}\n  \n')
    assert corrections.read(log) == [{"kind": "team"}]


def test_a_stage_without_corrections_of_its_kind_keeps_its_key(ball_scene):
    before = {n: r.key for n, r in run_pipeline(DEFAULT_STAGES, ball_scene, load_config()).items()}
    corrections.append(ball_scene.corrections_path, "event", [{"before": CANDIDATE, "after": None}])
    after = {n: r.key for n, r in run_pipeline(DEFAULT_STAGES, ball_scene, load_config()).items()}
    assert [n for n in before if before[n] != after[n]] == ["events", "review", "report"]


def test_an_event_nobody_can_tell_stays_a_candidate_and_takes_back_an_answer():
    made, still = [candidate(0.9, 1.5, (0, 1))], [(0.9, "possession_change", (0, 1), "inferred")]
    unknown = (CANDIDATE, "unknown")
    assert corrected_events(made, unknown) == still
    assert corrected_events(made, (CANDIDATE, event()), unknown) == still
    assert corrected_events(made, (CANDIDATE, None), unknown) == still
    assert corrected_events(made, unknown, (CANDIDATE, event())) == [(0.9, "turnover", (0, 1), "reviewed")]
    assert corrected_events(made, unknown, (CANDIDATE, None)) == []


def test_only_unknown_is_accepted_in_place_of_an_event():
    line = {"at": "now", "kind": "event", "before": CANDIDATE, "after": "maybe"}
    with pytest.raises(ScoutError, match="after"):
        corrections.read_events([line], ["red", "blue"])


def doubt_line(**change):
    here = {"time_s": 0.9, "x": 100.0, "y": 140.0}
    line = {"at": "10:00", "kind": "doubt", "doubt": "short_track", "time_s": 0.9, "end_s": 1.5}
    return {**line, "people": [here], "before": None, "after": "yes", **change}


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"doubt": "event"}, "doubt"),
        ({"after": None}, "after"),
        ({"after": "maybe"}, "after"),
        ({"before": "maybe"}, "before"),
        ({"end_s": 0.5}, "end_s can't be before"),
        ({"time_s": float("nan")}, "time_s"),
        ({"people": []}, "short_track needs 1"),
        ({"people": [{"time_s": 0.9, "x": 100.0}]}, "people.0.y"),
        ({"tracklet": 3}, "tracklet"),
    ],
)
def test_a_bad_doubt_line_is_refused_by_its_time(change, why):
    assert corrections.read_doubts([doubt_line()])[0].after == "yes"
    with pytest.raises(ScoutError, match=rf"corrections\.jsonl.*10:00.*{why}"):
        corrections.read_doubts([doubt_line(**change)])
