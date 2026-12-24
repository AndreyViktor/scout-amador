"""Scoring attack clips against a list of goals and shots: which have a clip, and what is left to watch."""

import pytest
from typer.testing import CliRunner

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
