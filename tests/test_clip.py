"""`scout clip`: a clip for labelling, cut from a game at a constant 30 fps (T108)."""

import cv2
import pytest
from typer.testing import CliRunner

from scout_amador.storage.workspace import Workspace


@pytest.mark.parametrize(("at", "first"), [("0.1", 1), ("0.15", 2)])  # on a frame, and between two
def test_clip_starts_on_the_first_frame_at_or_after_the_time(video, tmp_path, monkeypatch, at, first):
    from scout_amador.cli.main import app
    from scout_amador.pipeline.label import open_session

    data = tmp_path / "data"
    monkeypatch.setenv("SCOUT_DATA", str(data))
    added = CliRunner().invoke(app, ["games", "add", "dot", str(video)])
    assert added.exit_code == 0, added.output
    before = Workspace.ids(data)

    result = CliRunner().invoke(app, ["clip", "dot", "--at", at, "--seconds", "0.5"])
    assert result.exit_code == 0, result.output
    (clip,) = set(Workspace.ids(data)) - set(before)
    ws = Workspace.open(data, clip)

    payload = open_session(ws, None, lambda _: None).payload()
    assert payload["n"] == 15  # 0.5 s at the clip's 30 fps, whatever the game's rate
    assert all((ws.frames_dir / f"{n}.jpg").exists() for n in range(payload["n"]))
    picture = cv2.imread(str(ws.frames_dir / "0.jpg"))
    assert round(picture[10:30, 10:30].mean() / 10) == first
