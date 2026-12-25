"""Scoring the engine's possessions against labels: by team, by player, and what is left out."""

import json

import pytest
from typer.testing import CliRunner

from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FPS = 10.0
FRAMES = 120  # 12 s at 10 fps

# Engine: start_s, end_s (its last frame included), player number, team, frames.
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
        {"start_s": s, "end_s": e, "player_id": p, "team": team, "frames": n, "state": "inferred"}
        for s, e, p, team, n in ENGINE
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


PLAYERS = {1: "ana", 2: "bia", 3: "caio", 4: "ana", 5: "caio", 6: "caio"}


def _score(labels, engine=None, players=None):
    from scout_amador.evaluation.possession import score_possession

    possessions = _possessions() if engine is None else table("possessions", engine)
    return score_possession(possessions, labels, FRAMES, FPS, players)


def _five(row: dict) -> tuple:
    return tuple(row[k] for k in ("labelled_s", "reported_s", "right_s", "recall", "precision"))


def _label(start_s, end_s, team="red", player="ana") -> dict:
    return {"start_s": start_s, "end_s": end_s, "team": team, "player": player}


def _held(start_s, end_s, player=1, team="red") -> dict:
    frames = round((end_s - start_s) * FPS) + 1
    return {
        "start_s": start_s,
        "end_s": end_s,
        "player_id": player,
        "team": team,
        "frames": frames,
        "state": "inferred",
    }


def test_possession_is_scored_by_player_on_the_hand_example():
    score = _score(LABELS, players=PLAYERS)
    everyone = score["players"]
    assert _five(everyone) == pytest.approx((8.0, 5.5, 4.0, 0.5, 4 / 5.5))
    assert [row["name"] for row in everyone["each"]] == ["ana", "bia", "caio"]
    assert _five(_by_name(everyone, "ana")) == pytest.approx((2.0, 2.5, 1.5, 0.75, 0.6))
    assert _five(_by_name(everyone, "bia")) == pytest.approx((1.0, 1.5, 1.0, 1.0, 1 / 1.5))
    assert _five(_by_name(everyone, "caio")) == pytest.approx((5.0, 1.5, 1.5, 0.3, 1.0))

    without = _score(LABELS)
    assert without["players"] is None
    assert without["teams"] == score["teams"]


def test_a_right_player_with_an_uncertain_team_counts_by_player_only():
    score = _score([_label(1.0, 2.0)], [_held(1.0, 1.9, team="uncertain")], {1: "ana"})
    assert _five(score["teams"]) == (1.0, 0.0, 0.0, 0.0, None)
    assert [row["name"] for row in score["teams"]["each"]] == ["red"]
    assert _five(score["players"]) == (1.0, 1.0, 1.0, 1.0, 1.0)


@pytest.mark.parametrize("player", [None, "ana"])
def test_unsure_time_is_out_of_both_scores(player):
    score = _score([_label(1.0, 2.0, "unsure", player)], [_held(1.0, 1.9)], {1: "ana"})
    for block in (score["teams"], score["players"]):
        assert _five(block) == (0.0, 0.0, 0.0, None, None)
        assert block["each"] == []


def test_a_label_without_a_player_is_out_of_the_score_by_player_only():
    score = _score([_label(1.0, 2.0, player=None)], [_held(1.0, 1.9)], {1: "ana"})
    assert _five(score["teams"]) == (1.0, 1.0, 1.0, 1.0, 1.0)
    assert _five(score["players"]) == (0.0, 0.0, 0.0, None, None)


def test_a_possession_where_nobody_has_the_ball_is_wrong():
    score = _score([_label(1.0, 2.0)], [_held(3.0, 3.9)], {1: "ana"})
    for block in (score["teams"], score["players"]):
        assert _five(block) == (1.0, 1.0, 0.0, 0.0, 0.0)


def test_a_run_without_possessions_has_no_precision():
    score = _score([_label(1.0, 2.0)], [], {})
    for block in (score["teams"], score["players"]):
        assert _five(block) == (1.0, 0.0, 0.0, 0.0, None)


def test_the_frame_where_two_rows_touch_belongs_to_the_second():
    labels = [_label(1.0, 3.0), _label(3.0, 4.0, "blue", "caio")]
    assert _five(_score(labels, [_held(3.0, 3.0, team="blue")])["teams"])[1:3] == (0.1, 0.1)
    assert _five(_score(labels, [_held(3.0, 3.0, team="red")])["teams"])[1:3] == (0.1, 0.0)


def _write(tmp_path, content: str | bytes):
    path = tmp_path / "typed.csv"
    path.write_bytes(content.encode() if isinstance(content, str) else content)
    return path


def test_the_labels_take_columns_in_any_order_and_ignore_the_rest(tmp_path):
    from scout_amador.evaluation.possession import read_possession

    text = "﻿player,note,team,end_s,start_s\n Ana ,x, RED ,3, 1.5\n\n,,Unsure,4.25,3\nbia,,blue,12,5\n"
    assert read_possession(_write(tmp_path, text), ["red", "blue"], 12.0) == [
        {"start_s": 1.5, "end_s": 3.0, "team": "red", "player": "ana"},
        {"start_s": 3.0, "end_s": 4.25, "team": "unsure", "player": None},
        {"start_s": 5.0, "end_s": 12.0, "team": "blue", "player": "bia"},
    ]


def test_the_list_of_players_takes_several_tracklets_of_one_player(tmp_path):
    from scout_amador.evaluation.possession import read_players

    text = "note,player,tracklet\nx, Ana ,1\n\n,ANA, 12 \n,Bia,3\n"
    assert read_players(_write(tmp_path, text)) == {1: "ana", 12: "ana", 3: "bia"}


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("0:03,4,red,ana", "0:03"),
        (",4,red,ana", "in seconds"),
        ("nan,4,red,ana", "nan"),
        ("3,inf,red,ana", "inf"),
        ("-3,4,red,ana", "-3"),
        ("3,3,red,ana", "must be after the start"),
        ("4,3,red,ana", "must be after the start"),
        ("3,12.1,red,ana", "end of the video"),
        ("1.9,4,red,ana", "row above"),
        ("3,4,,ana", "isn't one of: red, blue, unsure"),
        ("3,4,green,ana", "green"),
        ("3,4,uncertain,ana", "uncertain"),
        ("3,4,red", "too few columns"),
        ('3,4,red,"ana', "a quote must close"),
    ],
)
def test_a_bad_label_is_refused_by_line(tmp_path, line, message):
    from scout_amador.evaluation.possession import read_possession

    path = _write(tmp_path, f"start_s,end_s,team,player\n1,2,red,ana\n\n{line}\n5,6,blue,caio\n")
    with pytest.raises(ScoutError) as e:
        read_possession(path, ["red", "blue"], 12.0)
    assert f"{path}, line 4: " in str(e.value)
    assert message in str(e.value)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("#12,bia", "#12"),
        ("1.5,bia", "1.5"),
        (",bia", "whole number"),
        ("2, ", "no player"),
        ("2", "too few columns"),
        ("1,bia", "already on the list"),
        ('2,"bia', "a quote must close"),
    ],
)
def test_a_bad_player_is_refused_by_line(tmp_path, line, message):
    from scout_amador.evaluation.possession import read_players

    path = _write(tmp_path, f"tracklet,player\n1,ana\n\n{line}\n5,caio\n")
    with pytest.raises(ScoutError) as e:
        read_players(path)
    assert f"{path}, line 4: " in str(e.value)
    assert message in str(e.value)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "cannot read"),
        (b"\xff\n", "cannot read"),
        (b"", "needs the columns"),
        (b"start_s,end_s,team\n1,2,red\n", "start_s, end_s, team and player"),
        (b"player\nana\n", "needs the columns"),
        (b"start_s,end_s,team,player,tracklet\n\n", "has no p"),
    ],
)
def test_an_unusable_file_is_refused(tmp_path, content, message):
    from scout_amador.evaluation.possession import read_players, read_possession

    path = tmp_path / "missing.csv" if content is None else _write(tmp_path, content)
    with pytest.raises(ScoutError, match=message) as e:
        read_possession(path, ["red", "blue"], 12.0)
    assert str(path) in str(e.value)
    if content is None or b"team\n" not in content:
        with pytest.raises(ScoutError):
            read_players(path)


@pytest.fixture
def game(tmp_path, monkeypatch):
    """A clip whose last run was written by hand: the example's possessions."""
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    ws = Workspace(tmp_path / "data", "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=FPS, width=320, height=240, files=[source]))
    folders = {"teams": ws.runs_dir / "teams/k1", "possession": ws.runs_dir / "possession/k2"}
    for folder in folders.values():
        folder.mkdir(parents=True)
    manifest = {"settings": {"teams": {"names": ["red", "blue"]}}}
    (folders["teams"] / "manifest.json").write_text(json.dumps(manifest))
    (ws.runs_dir / "latest.json").write_text(json.dumps({"teams": "teams/k1", "possession": "possession/k2"}))
    teams = [
        {"tracklet_id": t, "team": "red", "votes": 1, "frames": 1, "basis": "colour", "state": "inferred"}
        for t in range(1, 8)  # tracklet 7 never has the ball
    ]
    table("tracklet_teams", teams).write_parquet(folders["teams"] / "tracklet_teams.parquet")
    _possessions().write_parquet(folders["possession"] / "possessions.parquet")
    return ws


def _labels_file(tmp_path):
    rows = [f"{r['start_s']},{r['end_s']},{r['team']},{r['player'] or ''}\n" for r in LABELS]
    path = tmp_path / "labels.csv"
    path.write_text("start_s,end_s,team,player\n" + "".join(rows))
    return path


def _players_file(tmp_path, players: dict):
    path = tmp_path / "players.csv"
    path.write_text("tracklet,player\n" + "".join(f"{t},{name}\n" for t, name in players.items()))
    return path


def test_the_command_prints_both_scores_and_writes_nothing(game, tmp_path):
    from scout_amador.cli.main import app

    labels, players = _labels_file(tmp_path), _players_file(tmp_path, PLAYERS | {7: "duda"})
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    result = CliRunner().invoke(app, ["score-possession", "clip1", str(labels), "--players", str(players)])
    assert result.exit_code == 0, result.output
    lines = [" ".join(line.split()) for line in result.output.splitlines()]
    assert lines == [
        "by team: labelled 8.0 s, reported 5.0 s, right 4.0 s, recall 50.0%, precision 80.0%",
        "blue labelled 5.0 s, reported 1.0 s, right 1.0 s, recall 20.0%, precision 100.0%",
        "red labelled 3.0 s, reported 4.0 s, right 3.0 s, recall 100.0%, precision 75.0%",
        "by player: labelled 8.0 s, reported 5.5 s, right 4.0 s, recall 50.0%, precision 72.7%",
        "ana labelled 2.0 s, reported 2.5 s, right 1.5 s, recall 75.0%, precision 60.0%",
        "bia labelled 1.0 s, reported 1.5 s, right 1.0 s, recall 100.0%, precision 66.7%",
        "caio labelled 5.0 s, reported 1.5 s, right 1.5 s, recall 30.0%, precision 100.0%",
    ]
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


def test_the_command_without_players_says_so_and_shows_a_dash_for_no_ratio(game, tmp_path):
    from scout_amador.cli.main import app

    labels = tmp_path / "labels.csv"
    labels.write_text("start_s,end_s,team,player\n0,12,unsure,\n")
    result = CliRunner().invoke(app, ["score-possession", "clip1", str(labels)])
    assert result.exit_code == 0, result.output
    team, player = result.output.splitlines()
    assert team.endswith("recall -, precision -")
    assert "not scored" in player and "--players" in player


@pytest.mark.parametrize(
    ("players", "message"),
    [
        ({t: name for t, name in PLAYERS.items() if t not in (3, 5)}, "missing: 3, 5"),
        (PLAYERS | {40: "duda"}, "no tracklet 40"),
    ],
)
def test_a_list_of_players_that_does_not_fit_the_run_is_refused(game, tmp_path, players, message):
    from scout_amador.pipeline.possession_score import score_game

    path = _players_file(tmp_path, players)
    with pytest.raises(ScoutError, match=message) as e:
        score_game(game, _labels_file(tmp_path), path)
    assert str(path) in str(e.value)


def test_a_game_without_a_run_is_refused(game, tmp_path):
    from scout_amador.pipeline.possession_score import score_game

    (game.runs_dir / "latest.json").unlink()
    with pytest.raises(ScoutError, match="scout run clip1"):
        score_game(game, _labels_file(tmp_path))


def test_a_run_from_before_possession_went_by_player_is_refused(game, tmp_path):
    from scout_amador.pipeline.possession_score import score_game

    old = _possessions().rename({"player_id": "tracklet_id"})
    old.write_parquet(game.runs_dir / "possession/k2/possessions.parquet")
    with pytest.raises(ScoutError, match="scout run clip1"):
        score_game(game, _labels_file(tmp_path))
