"""Scoring attack clips against a list of goals and shots: which have a clip, and what is left to watch."""

import pytest
from typer.testing import CliRunner

from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

# Ten minutes at 10 fps. Clip a covers 50-70 s, clip b covers 195-215 s.
ATTACKS = "file,start_s,end_s,goals,attacks\na.mp4,50.0,70.0,left,1\nb.mp4,195.0,215.0,right,1\n"
LIST = "time,type,note\n1:00,goal,inside a\n5:00,shot,far from both\n3:20,goal,inside b\n"


@pytest.fixture
def game(tmp_path, monkeypatch):
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    ws = Workspace(tmp_path, "go1")
    source = SourceFile(path="missing.mp4", frames=6000, fingerprint="abc")
    ws.create(GameInfo(id="go1", kind="game", fps=10.0, width=320, height=240, files=[source]))
    ws.attacks_dir.mkdir()
    (ws.attacks_dir / "attacks.csv").write_text(ATTACKS)
    return ws


def _line(output: str, time: str) -> str:
    found = [line for line in output.splitlines() if time in line]
    assert len(found) == 1, output
    return found[0]


def test_each_goal_and_shot_says_which_clip_has_it(game, tmp_path):
    from scout_amador.cli.main import app

    listing = tmp_path / "list.csv"
    listing.write_text(LIST)
    result = CliRunner().invoke(app, ["score-attacks", "go1", str(listing)])

    assert result.exit_code == 0, result.output
    assert "a.mp4" in _line(result.output, "1:00")
    assert "b.mp4" in _line(result.output, "3:20")
    assert ".mp4" not in _line(result.output, "5:00")
    assert "2 of 2" in result.output  # goals: both have a clip
    assert "0 of 1" in result.output  # shots: none does


def _score(listing, text: str) -> str:
    from scout_amador.cli.main import app

    listing.write_text(text)
    result = CliRunner().invoke(app, ["score-attacks", "go1", str(listing)])
    assert result.exit_code == 0, result.output
    return result.output


def test_what_is_left_to_watch(game, tmp_path):
    assert "2 clips: 0.7 of 10.0 minutes to watch (7%)" in _score(tmp_path / "list.csv", LIST)


def test_a_near_goal_is_counted_apart(game, tmp_path):
    out = _score(tmp_path / "list.csv", "time,type\n1:00,goal\n1:15,goal\n9:00,goal\n")
    assert "near a.mp4, 5.0 s away" in _line(out, "1:15")
    assert "goals: 1 of 3 have a clip, 1 near one" in out
    assert "shots: none on the list" in out


def test_no_clips_at_all_is_a_score_but_a_missing_list_of_clips_is_not(game, tmp_path):
    listed = game.attacks_dir / "attacks.csv"
    listed.write_text(ATTACKS.splitlines()[0] + "\n")
    out = _score(tmp_path / "list.csv", LIST)
    assert "goals: 0 of 2 have a clip" in out
    assert "0 clips: 0.0 of 10.0 minutes to watch (0%)" in out

    from scout_amador.core.config import load_config
    from scout_amador.pipeline.score import score_attacks

    listed.unlink()
    with pytest.raises(ScoutError, match="scout attacks go1"):
        score_attacks(game, tmp_path / "list.csv", load_config())


@pytest.mark.parametrize(
    ("time_s", "result", "file", "away_s"),
    [
        (60, "yes", "a", 0),
        (50, "yes", "a", 0),
        (70, "yes", "a", 0),
        (40, "near", "a", 10),
        (80, "near", "a", 10),
        (39, "no", None, None),
        (81, "no", None, None),
        (84, "near", "b", 8),  # clip a is 14 s away
        (95, "yes", "b", 0),
    ],
)
def test_a_time_gets_the_nearest_clip_within_reach(time_s, result, file, away_s):
    from scout_amador.evaluation.attacks import match_clips

    clips = [{"file": "a", "start_s": 50.0, "end_s": 70.0}, {"file": "b", "start_s": 92.0, "end_s": 99.0}]
    [row] = match_clips([{"time_s": time_s, "type": "goal"}], clips, 10.0)
    assert (row["result"], row["file"], row["away_s"]) == (result, file, away_s)


def test_between_two_clips_the_nearest_wins_and_the_limit_is_exact():
    from scout_amador.evaluation.attacks import match_clips

    clips = [{"file": "a", "start_s": 50.0, "end_s": 70.0}, {"file": "b", "start_s": 79.8, "end_s": 99.0}]
    rows = match_clips([{"time_s": 74}, {"time_s": 76}], clips, 10.0)
    assert [r["file"] for r in rows] == ["a", "b"]
    [row] = match_clips([{"time_s": 342}], [{"file": "c", "start_s": 351.8, "end_s": 365.8}], 9.8)
    assert row["result"] == "near"  # 351.8 - 342 is a hair over 9.8 in floating point


def test_the_list_takes_both_time_forms_and_ignores_the_rest(tmp_path):
    from scout_amador.evaluation.attacks import read_known

    listing = tmp_path / "list.csv"
    listing.write_text("note,type,time\nx, Goal,5:57\n\n,shot,75:03\n,SHOT, 1:15:03 \n", encoding="utf-8-sig")
    rows = read_known(listing, 5400)
    assert [(r["time_s"], r["type"]) for r in rows] == [(357, "goal"), (4503, "shot"), (4503, "shot")]


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("5.57,goal", "5.57"),
        ("5:7,goal", "5:7"),
        ("5:75,goal", "5:75"),
        ("0:60:00,goal", "0:60:00"),
        ("0:5:07,goal", "0:5:07"),
        (",goal", "must look like"),
        ("1:00,corner", "corner"),
        ("1:00,", "isn't one of"),
        ("1:00", "isn't one of"),
        ("10:01,goal", "after the end"),
        ("5:57:00,goal", "after the end"),  # what a spreadsheet makes of 5:57
    ],
)
def test_a_bad_line_is_refused_by_number(tmp_path, line, message):
    from scout_amador.evaluation.attacks import read_known

    listing = tmp_path / "list.csv"
    listing.write_text(f"time,type\n1:00,goal\n\n{line}\n2:00,shot\n")
    with pytest.raises(ScoutError) as e:
        read_known(listing, 600)
    assert f"{listing}, line 4: " in str(e.value)
    assert message in str(e.value)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "cannot read"),
        (b"time,type\n1:00,goal,\xff\n", "cannot read"),
        (b"", "needs the columns"),
        (b"time,note\n1:00,x\n", "needs the columns"),
        (b"time;type\n1:00;goal\n", "separated by commas"),
        (b"time,type\n\n", "no goals or shots"),
    ],
)
def test_an_unusable_list_is_refused(tmp_path, content, message):
    from scout_amador.evaluation.attacks import read_known

    listing = tmp_path / "list.csv"
    if content is not None:
        listing.write_bytes(content)
    with pytest.raises(ScoutError, match=message) as e:
        read_known(listing, 600)
    assert str(listing) in str(e.value)


@pytest.mark.parametrize(
    "lines",
    [
        '1:00,goal,"open\n2:00,goal,\n3:00,goal,\n',  # never closes
        '1:00,goal,"open\n2:00,goal,"a note"\n3:00,goal,\n',  # meets the quote that opens a later note
        '1:00,goal,"open\n2:00,goal,a note"\n3:00,goal,\n',  # meets one that closes it: valid CSV
        '1:00,goal,"a" note\n2:00,goal,\n',  # text after the quote
    ],
)
def test_a_quote_that_does_not_close_on_its_line_is_refused(tmp_path, lines):
    from scout_amador.evaluation.attacks import read_known

    listing = tmp_path / "list.csv"
    listing.write_text(f"time,type,note\n0:30,goal,\n\n{lines}")
    with pytest.raises(ScoutError) as e:
        read_known(listing, 600)
    assert f"{listing}, line 4: a quote must close" in str(e.value)


def test_a_closed_quote_is_fine(tmp_path):
    from scout_amador.evaluation.attacks import read_known

    listing = tmp_path / "list.csv"
    listing.write_text(
        '"time","type","note"\r\n1:00,goal,"far post, a ""rocket"""\r\n2:00,shot,a "save"\r\n', newline=""
    )
    assert [r["time_s"] for r in read_known(listing, 600)] == [60, 120]
