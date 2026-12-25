"""The page that reviews the doubts: what it is given, what it saves, and what the next run applies."""

import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from test_corrections import CANDIDATE, ball_scene  # noqa: F401  one candidate, both teams uncertain
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.review import corrections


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


#: The moment without the ball isn't filled, and is a doubt, so the scene has one of each kind.
ALL_KINDS = {"ball_path": {"max_gap_s": 0.3}, "review": {"ball_gap_s": 0.2}}


@pytest.fixture
def scene(ball_scene):  # noqa: F811
    run_pipeline(DEFAULT_STAGES, ball_scene, load_config(ALL_KINDS))
    return ball_scene


@pytest.fixture
def clips(tmp_path, monkeypatch):
    """A folder for the clips, which are made with an encoder that works everywhere."""
    from scout_amador.video import encode

    monkeypatch.setattr(encode, "_h264", lambda: ["-c:v", "libx264", "-crf", "10"])
    folder = tmp_path / "clips"
    folder.mkdir()
    return folder


def open_scene(game, folder, **page):
    from scout_amador.pipeline.doubt_review import open_doubts

    return open_doubts(game, load_config({**ALL_KINDS, "review_page": page}), folder)


def find(session, kind):
    return next(i for i, d in enumerate(session.doubts) if d["kind"] == kind)


def answers(session):
    return [d["answer"] for d in session.payload()["doubts"]]


def logged(game, kind):
    lines = corrections.read(game.corrections_path)
    return [{k: v for k, v in c.items() if k not in ("at", "kind")} for c in lines if c["kind"] == kind]


def run_again(game):
    done = run_pipeline(DEFAULT_STAGES, game, load_config(ALL_KINDS))
    return [n for n, r in done.items() if not r.cached]


# C1: what is shown and played.


def test_the_page_gets_every_doubt_in_the_order_of_the_queue(scene, clips):
    queue = table_of(scene, "review", "review_queue")
    data = open_scene(scene, clips).payload()
    assert {q["kind"] for q in queue} == {"event", "ball_gap", "id_switch", "short_track"}
    for key in ("kind", "time_s", "end_s", "reason", "why"):
        assert [d[key] for d in data["doubts"]] == [q[key] for q in queue]
    assert data["choices"] == ["red", "blue", "uncertain"]
    first = data["doubts"][0]
    assert first["question"] == "Did the ball go from P0 to P1?"
    assert first["people"] == [{"name": "P0", "team": "uncertain"}, {"name": "P1", "team": "uncertain"}]
    assert "Are #0 and #1 the same person?" in [d["question"] for d in data["doubts"]]


def frames_in(path):
    """The number of each frame of the scene's video, from the brightness in its corner."""
    from scout_amador.video.reader import read_frames

    return [round(image[35, 10].mean() / 10) for _, image in read_frames(path)]


def test_the_parts_of_a_doubt_hold_every_frame_once(scene, clips):
    session = open_scene(scene, clips, before_s=0.3, after_s=0.2, part_s=0.5)
    event = find(session, "event")  # from 0.9 to 1.5 s, at 10 fps
    parts = [frames_in(session.clip(event, p)) for p in range(session.doubts[event]["parts"])]
    assert len(parts) == 3 and max(map(len, parts)) <= 5
    assert [n for part in parts for n in part] == list(range(6, 18))
    assert sorted(p.name for p in clips.iterdir()) == [f"{event}-{p}.mp4" for p in range(3)]


def test_a_clip_stops_where_the_game_starts_and_ends(scene, clips):
    session = open_scene(scene, clips)
    assert {d["parts"] for d in session.doubts} == {1}
    assert frames_in(session.clip(0, 0)) == list(range(25))


@pytest.mark.parametrize(
    ("time_s", "end_s", "part_s", "expected"),
    [
        (100.0, 101.0, 20.0, [(970, 1041)]),
        (100.0, 133.9, 20.0, [(970, 1170), (1170, 1370)]),
        (0.0, 0.0, 20.0, [(0, 31)]),
        (199.9, 199.9, 20.0, [(1969, 2000)]),
        (0.0, 0.0, 0.001, [(n, n + 1) for n in range(31)]),
    ],
)
def test_parts_are_equal_and_stay_in_the_game(time_s, end_s, part_s, expected):
    from scout_amador.pipeline.doubt_review import frame_parts

    page = load_config({"review_page": {"part_s": part_s}}).review_page
    assert frame_parts(time_s, end_s, 10.0, 2000, page) == expected


def test_the_people_in_doubt_are_the_ones_marked(scene, clips, monkeypatch):
    from scout_amador.pipeline import overlay

    session, seen = open_scene(scene, clips), []
    monkeypatch.setattr(overlay, "draw", lambda *a: seen.append(a[-1]))
    marked = {}
    for i, d in enumerate(session.doubts):
        session.clip(i, 0)
        marked[d["question"]] = seen[-1]
    assert marked["Did the ball go from P0 to P1?"] == {0, 1}
    assert marked["Are #0 and #2 the same person?"] == {0, 2}
    assert marked["Is #2 one of the players?"] == {2}
    assert marked["Is there play while the ball isn't seen?"] == set()


def test_only_marked_people_stand_out():
    from scout_amador.render.overlay import draw

    def picture(marked):
        image = np.zeros((240, 320, 3), np.uint8)
        people = [
            {"tracklet_id": i, "player_id": i, "team": "red", "x1": x, "y1": 100, "x2": x + 30, "y2": 180}
            for i, x in enumerate((50, 200))
        ]
        draw(image, 0.0, people, [], None, 1, None, marked)
        lit = image[31:].any(axis=2)  # below the line of text
        return lit[:, :160].sum(), lit[:, 160:].sum(), image[90, 40:120].any(), image[90, 190:270].any()

    first, second, first_label, second_label = picture({0})
    assert first > second and (first_label, second_label) == (True, False)
    assert picture(set())[2:] == (False, False)
    assert picture(None)[2:] == (True, True)


def test_two_requests_for_a_part_make_it_once(tmp_path):
    from scout_amador.review.doubt_review.server import DoubtSession

    made, together = [], threading.Barrier(2)

    def make(doubt, part, out):
        made.append((doubt, part))
        out.write_bytes(b"clip")

    session = DoubtSession("g", ["red"], [{"parts": 1}], {}, make, tmp_path, tmp_path / "log")

    def ask(_):
        together.wait()
        return session.clip(0, 0).read_bytes()

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(ask, range(2))) == [b"clip"] * 2
    assert made == [(0, 0)]
    assert session.clip(0, 1) is None and session.clip(1, 0) is None


def test_a_clip_that_fails_leaves_nothing_and_none_is_made_after_closing(tmp_path):
    from scout_amador.review.doubt_review.server import DoubtSession

    def make(doubt, part, out):
        out.write_bytes(b"half")
        raise ScoutError("the drive is gone")

    session = DoubtSession("g", ["red"], [{"parts": 1}], {}, make, tmp_path, tmp_path / "log")
    with pytest.raises(ScoutError, match="the drive is gone"):
        session.clip(0, 0)
    session.close()
    with pytest.raises(ScoutError, match="stopped"):
        session.clip(0, 0)
    assert list(tmp_path.iterdir()) == []


def test_after_another_run_the_old_page_makes_no_clip_but_still_saves(scene, clips):
    session = open_scene(scene, clips)
    run_pipeline(DEFAULT_STAGES, scene, load_config())
    with pytest.raises(ScoutError, match="open `scout review scene` again"):
        session.clip(0, 0)
    session.update([{"doubt": 0, "answer": "no"}])
    assert len(logged(scene, "event")) == 1


# C2: answers are kept.


def test_answers_are_still_there_when_the_page_opens_again(scene, clips):
    session = open_scene(scene, clips)
    given = [["yes", "no", "unknown"][i % 3] for i in range(len(session.doubts))]
    for i, a in enumerate(given):
        session.update([{"doubt": i, "answer": a}])
    assert answers(session) == given == answers(open_scene(scene, clips))
    session.update([{"doubt": i, "answer": "unknown"} for i in range(len(given))])
    assert answers(open_scene(scene, clips)) == ["unknown"] * len(given)
    run_again(scene)
    assert answers(open_scene(scene, clips)) == ["unknown"] * len(given)


def test_the_same_answer_twice_is_one_line_and_a_change_is_another(scene, clips):
    session = open_scene(scene, clips)
    track = find(session, "short_track")
    for a in ("yes", "yes", "no"):
        session.update([{"doubt": track, "answer": a}])
        session.update([{"doubt": 0, "answer": a, "teams": ["red", "red"]}])
    session = open_scene(scene, clips)
    session.update([{"doubt": track, "answer": "no"}, {"doubt": 0, "answer": "no"}])
    assert [(c["before"], c["after"]) for c in logged(scene, "doubt")] == [(None, "yes"), ("yes", "no")]
    assert [c["after"] and c["after"]["type"] for c in logged(scene, "event")] == ["pass", None]
    assert len(logged(scene, "team")) == 2


def test_an_answer_about_one_pair_leaves_the_other_pair_open(scene, clips):
    session = open_scene(scene, clips)
    one, other = (i for i, d in enumerate(session.doubts) if d["kind"] == "id_switch")
    session.update([{"doubt": other, "answer": "yes"}])
    [line] = logged(scene, "doubt")
    assert [p["x"] for p in line["people"]] == [100.0, 150.0] and line["doubt"] == "id_switch"
    again = answers(open_scene(scene, clips))
    assert (again[one], again[other]) == (None, "yes")


def test_an_answer_about_other_people_at_the_same_times_is_not_shown(scene, clips):
    other = json.loads(json.dumps(CANDIDATE))
    other["to"]["x"] = 150.0  # the person of tracklet 2, not 1
    corrections.append(scene.corrections_path, "event", [{"before": other, "after": None}])
    assert answers(open_scene(scene, clips))[0] is None


# C3 and C4: what the next run does with them.


def test_an_event_line_holds_the_candidate_and_its_places(scene, clips):
    open_scene(scene, clips).update([{"doubt": 0, "answer": "no"}])
    [line] = logged(scene, "event")
    assert line["after"] is None and line["before"]["type"] == CANDIDATE["type"]
    for side in ("from", "to"):
        assert line["before"][side] == pytest.approx(CANDIDATE[side])


@pytest.mark.parametrize(
    ("teams", "kind"),
    [(["red", "red"], "pass"), (["red", "blue"], "turnover"), (["red", "uncertain"], "possession_change")],
)
def test_the_teams_of_a_yes_give_its_type(scene, clips, teams, kind):
    open_scene(scene, clips).update([{"doubt": 0, "answer": "yes", "teams": teams}])
    assert run_again(scene)[0] == "teams"
    [event] = table_of(scene, "events", "events")
    assert (event["type"], event["state"]) == (kind, "reviewed")
    assert [event["from_team"], event["to_team"]] == teams


def test_a_no_removes_the_candidate_and_keeps_the_teams_that_were_seen(scene, clips):
    open_scene(scene, clips).update([{"doubt": 0, "answer": "no", "teams": ["uncertain", "blue"]}])
    [team] = logged(scene, "team")
    assert (team["x"], team["before"], team["after"]) == (50.0, "uncertain", "blue")
    run_again(scene)
    assert table_of(scene, "events", "events") == []
    assert [r["team"] for r in table_of(scene, "teams", "tracklet_teams")] == [
        "uncertain",
        "blue",
        "uncertain",
    ]


def test_not_knowing_takes_back_a_yes_and_the_doubt_returns(scene, clips):
    session = open_scene(scene, clips)
    session.update([{"doubt": 0, "answer": "yes"}])
    run_again(scene)
    assert [d["kind"] for d in open_scene(scene, clips).doubts].count("event") == 0
    session.update([{"doubt": 0, "answer": "unknown"}])
    run_again(scene)
    [event] = table_of(scene, "events", "events")
    assert event["state"] == "inferred"
    again = open_scene(scene, clips)
    assert answers(again)[find(again, "event")] == "unknown"


def test_answers_about_tracks_and_the_ball_redo_nothing(scene, clips):
    session = open_scene(scene, clips)
    for kind in ("id_switch", "short_track", "ball_gap"):
        session.update([{"doubt": find(session, kind), "answer": "yes"}])
    assert len(logged(scene, "doubt")) == 3
    assert run_again(scene) == []


def test_a_changed_team_reaches_the_other_doubts_about_that_tracklet(tmp_path):
    from scout_amador.review.doubt_review.server import DoubtSession
    from scout_amador.review.doubt_review.teams import KnownTeams

    def doubt(start, a, b):
        places = [{"time_s": start, "x": a, "y": 1.0}, {"time_s": start + 1, "x": b, "y": 1.0}]
        people = [{"name": f"P{t}", "tracklet": t, "place": at} for t, at in zip((a, b), places, strict=True)]
        sides = {k: {**at, "team": "uncertain"} for k, at in zip(("from", "to"), places, strict=True)}
        before = {"type": "possession_change", **sides}
        shown = dict.fromkeys(("time_s", "end_s", "question", "reason", "why"), "") | {"parts": 1}
        return {**shown, "kind": "event", "people": people, "before": before, "answer": None, "said": None}

    log = tmp_path / "corrections.jsonl"
    doubts = [doubt(1.0, 1, 2), doubt(5.0, 2, 3), doubt(9.0, 1, 3)]
    teams = KnownTeams({1: 1, 2: 2, 3: 3}, {})
    session = DoubtSession("g", ["red", "blue"], doubts, teams, None, tmp_path, log)
    session.update([{"doubt": 0, "answer": "yes", "teams": ["red", "red"]}])
    session.update([{"doubt": 2, "answer": "yes"}])
    assert session.payload()["doubts"][1]["people"][0] == {"name": "P2", "team": "red"}
    session.update([{"doubt": 1, "answer": "no", "teams": ["blue", "uncertain"]}])
    lines = corrections.read(log)
    said = corrections.read_events([c for c in lines if c["kind"] == "event"], ["red", "blue"])
    # The first yes is said again with the new team, and the third event, without that tracklet, isn't.
    assert [(c.before.from_.time_s, c.after and c.after.type) for c in said] == [
        (1.0, "pass"),
        (9.0, "possession_change"),
        (5.0, None),
        (1.0, "turnover"),
    ]
    assert [c["after"] for c in lines if c["kind"] == "team"] == ["red", "red", "blue"]


@pytest.fixture
def joined(video, tmp_path, monkeypatch):
    """Two doubts about a player of two tracklets: P0 to P1 on #0 (x=100), then P1 to P0 on #2 (x=140)."""
    from test_linking_stage import SceneWithBall

    from scout_amador.pipeline import detect
    from scout_amador.pipeline.register import register

    class PassAndReturn(SceneWithBall):
        """Somebody at x=190 all the time has the ball in the middle."""

        def __call__(self, rgb):
            n = round(rgb[10, 10].mean() / 10)
            with_ball = [100.0] if n < 6 else [190.0] if 8 <= n < 17 else [140.0] if n >= 19 else []
            other = [100.0] if n < 10 else [140.0] if n >= 14 else []
            self.early = self.late = [*with_ball, *(x for x in (*other, 190.0) if x not in with_ball)]
            self.leave = 25 if with_ball else 0
            self.back = 0 if with_ball else 25
            return super().__call__(rgb) if with_ball else self.people(self.early)

    monkeypatch.setattr(detect, "make_detector", lambda *a: PassAndReturn([], []))
    return register(tmp_path / "data", "scene", video, "clip")


def say_teams(game, *teams):
    places = [(0.2, 100.0), (0.2, 190.0), (2.0, 140.0)]
    lines = [
        {"time_s": t, "x": x, "y": 140.0, "before": "uncertain", "after": team}
        for (t, x), team in zip(places, teams, strict=True)
        if team
    ]
    corrections.append(game.corrections_path, "team", lines)
    run_pipeline(DEFAULT_STAGES, game, load_config(ALL_KINDS))
    players = {r["tracklet_id"]: r["player_id"] for r in table_of(game, "linking", "tracklet_players")}
    assert players == {0: 0, 1: 1, 2: 0}


def shown_teams(session):
    return [[p["team"] for p in d["people"]] for d in session.payload()["doubts"] if d["kind"] == "event"]


def event_doubts(session):
    return [i for i, d in enumerate(session.doubts) if d["kind"] == "event"]


def test_a_team_on_another_tracklet_of_the_player_leaves_an_earlier_yes_alone(joined, clips):
    say_teams(joined, "red", "red", "red")
    session = open_scene(joined, clips)
    first, second = event_doubts(session)
    assert shown_teams(session) == [["red", "red"], ["red", "red"]]
    session.update([{"doubt": first, "answer": "yes", "teams": ["red", "red"]}])
    session.update([{"doubt": second, "answer": "yes", "teams": ["red", "blue"]}])
    for s in (session, open_scene(joined, clips)):
        assert shown_teams(s) == [["red", "red"], ["red", "blue"]]
    assert len(logged(joined, "event")) == 2

    run_again(joined)
    events = table_of(joined, "events", "events")
    assert [(e["type"], e["from_team"], e["to_team"], e["state"]) for e in events] == [
        ("pass", "red", "red", "reviewed"),
        ("turnover", "red", "blue", "reviewed"),
    ]
    teams = {r["tracklet_id"]: r["team"] for r in table_of(joined, "teams", "tracklet_teams")}
    assert teams == {0: "red", 1: "red", 2: "blue"}


def test_a_team_fills_in_an_unknown_tracklet_until_a_yes_keeps_it(joined, clips):
    say_teams(joined, None, "red", None)
    session = open_scene(joined, clips)
    first, second = event_doubts(session)
    session.update([{"doubt": second, "answer": "no", "teams": ["red", "blue"]}])
    assert shown_teams(session)[0] == ["blue", "red"] == shown_teams(open_scene(joined, clips))[0]
    session.update([{"doubt": first, "answer": "yes"}])
    session.update([{"doubt": second, "answer": "no", "teams": ["red", "red"]}])
    for s in (session, open_scene(joined, clips)):
        assert shown_teams(s) == [["blue", "red"], ["red", "red"]]
    assert [c["after"] and c["after"]["type"] for c in logged(joined, "event")] == [None, "turnover"]


def test_teams_that_disagree_fill_in_nothing():
    from scout_amador.review.doubt_review.teams import KnownTeams

    teams = KnownTeams({1: 1, 2: 1, 3: 1, 4: 4}, {1: "red", 4: "blue"})
    assert [teams.of(t) for t in (1, 2, 3, 4)] == ["red", "red", "red", "blue"]
    teams.say(2, "blue")
    assert [teams.of(t) for t in (1, 2, 3)] == ["red", "blue", "uncertain"]
    teams.say(3, "uncertain")
    teams.say(1, "blue")
    assert teams.of(3) == "uncertain"


# C5: what is refused.


@pytest.mark.parametrize(
    "bad",
    [
        {},
        [],
        ["yes"],
        [{"doubt": 99, "answer": "yes"}],
        [{"doubt": -1, "answer": "yes"}],
        [{"doubt": True, "answer": "yes"}],
        [{"doubt": "0", "answer": "yes"}],
        [{"doubt": 0, "answer": "maybe"}],
        [{"doubt": 0, "answer": ["yes"]}],
        [{"doubt": 0}],
        [{"doubt": 0, "answer": "yes", "teams": ["red", "green"]}],
        [{"doubt": 0, "answer": "yes", "teams": ["red"]}],
        [{"doubt": 0, "answer": "yes", "teams": "red"}],
        [{"doubt": 1, "answer": "yes", "teams": ["red", "blue"]}],
        [{"doubt": 1, "answer": "yes"}, {"doubt": 0, "answer": "maybe"}],
    ],
)
def test_a_bad_answer_saves_nothing(scene, clips, bad):
    session = open_scene(scene, clips)
    session.update([{"doubt": 0, "answer": "unknown"}])
    saved = scene.corrections_path.read_bytes()
    with pytest.raises(ValueError):
        session.update(bad)
    assert scene.corrections_path.read_bytes() == saved
    assert answers(session)[1:] == [None] * (len(session.doubts) - 1)


def test_a_game_without_a_run_is_refused(workspace, clips):
    with pytest.raises(ScoutError, match="use `scout run game1`"):
        open_scene(workspace, clips)


def test_a_run_from_before_the_cuts_is_refused(scene, clips):
    latest = scene.runs_dir / "latest.json"
    runs = json.loads(latest.read_text())
    del runs["cuts"]
    latest.write_text(json.dumps(runs))
    with pytest.raises(ScoutError, match="before the cuts stage; use `scout run scene` again"):
        open_scene(scene, clips)


def test_a_game_without_its_video_is_refused(scene, clips):
    scene.videos()[0][0].unlink()
    with pytest.raises(ScoutError, match="the source video of 'scene' isn't here"):
        open_scene(scene, clips)


@pytest.mark.parametrize("kind", ["event", "team", "doubt"])
def test_a_bad_line_in_the_log_is_refused(scene, clips, kind):
    corrections.append(scene.corrections_path, kind, [{"after": "x"}])
    with pytest.raises(ScoutError, match=rf"corrections\.jsonl, {kind} line"):
        open_scene(scene, clips)


def test_a_run_with_other_teams_is_refused(scene, clips):
    from scout_amador.pipeline.doubt_review import open_doubts

    open_scene(scene, clips).update([{"doubt": 0, "answer": "no", "teams": ["red", "blue"]}])
    run_again(scene)
    scene.corrections_path.unlink()
    with pytest.raises(ScoutError, match=r"other teams \(blue, red\)"):
        open_doubts(scene, load_config({"teams": {"names": ["green", "yellow"]}}), clips)


@pytest.fixture
def call(scene, clips):
    from scout_amador.review.doubt_review.server import make_server

    server = make_server(open_scene(scene, clips), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def ask(path, data=None, **headers):
        body = None if data is None else json.dumps(data).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(base + path, body, headers)) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    yield ask
    server.shutdown()
    server.server_close()


def test_the_server_plays_and_saves_and_refuses_other_websites(scene, call):
    assert b"Review the doubts" in call("/")[1]
    status, body, headers = call("/clips/0/0", Range="bytes=0-0")
    assert (status, len(body)) == (206, 1) and headers["Content-Type"] == "video/mp4"
    for path in ("/clips/99/0", "/clips/0/1", "/clips/0", "/clips/0/0.mp4", "/clips/../latest.json", "/x"):
        assert call(path)[0] == 404
    answer = [{"doubt": 0, "answer": "yes", "teams": ["red", "blue"]}]
    evil = {"Origin": "http://evil.example"}
    assert [call(*a, **evil)[0] for a in (("/api/answer", answer), ("/clips/0/0",), ("/",))] == [403] * 3
    status, body, _ = call("/api/answer", [{"doubt": 0, "answer": "maybe"}])
    assert status == 400 and "yes, no, unknown" in json.loads(body)["error"]
    assert call("/x", answer)[0] == 404
    assert not scene.corrections_path.exists()
    status, body, _ = call("/api/answer", answer)
    assert (status, json.loads(body)["doubts"][0]["answer"]) == (200, "yes")
    assert json.loads(call("/api/data")[1])["doubts"][0]["people"][0]["team"] == "red"


def test_the_page_says_why_a_clip_cannot_be_made(scene, call):
    scene.videos()[0][0].unlink()
    status, body, _ = call("/clips/0/0")
    assert status == 500 and "isn't here" in json.loads(body)["error"]


# The command.


def test_an_empty_queue_is_said_and_is_no_error(video, tmp_path, monkeypatch):
    from test_linking_stage import run_scene

    from scout_amador.cli.main import app

    run_scene(video, tmp_path, monkeypatch, early=[], late=[])
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    result = CliRunner().invoke(app, ["review", "scene"])
    assert (result.exit_code, result.output) == (
        0,
        "nothing to review: the last run of scene left no doubts\n",
    )


def test_the_command_removes_the_clips_when_it_stops(scene, clips, tmp_path, monkeypatch):
    from scout_amador.cli import main
    from scout_amador.review.doubt_review import server

    folders = []

    def serve(session, browser):
        folders.append(session.clip(0, 0).parent)
        assert browser is False

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(server, "make_server", lambda session, port: session)
    monkeypatch.setattr(main, "_serve", serve)
    result = CliRunner().invoke(main.app, ["review", "scene", "--no-browser"])
    assert result.exit_code == 0 and "scout run scene" in result.output
    assert not folders[0].exists()
