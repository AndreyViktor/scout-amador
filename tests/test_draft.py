"""`scout draft`: Opus drafts a clip's ball labels in an empty folder; the importer checks the CSV (ADR-015).

No test runs the real `claude`: a fake one comes first on the PATH and writes what the test gives it.
"""

import os
import stat
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FRAMES = 4
# Frame 0 detected, frame 1 interpolated, frame 2 hidden, frame 3 placed by hand.
GOOD = [
    "frame,time_s,x,y,visibility,source",
    "0,0.0,10,20,visible,detected",
    "1,0.1,12,20,visible,interpolated",
    "2,0.2,,,hidden,",
    "3,0.3,14,20,visible,manual",
]
# Copies draft.csv to the working folder, then replies as `claude --output-format json` does.
FAKE_CLAUDE = """#!PYTHON
import pathlib, shutil, sys
here = pathlib.Path(__file__).resolve().parent
sys.stdin.read()
if (here / "draft.csv").exists():
    shutil.copy(here / "draft.csv", "draft.csv")
print('{"type": "result", "is_error": false, "result": "done"}')
"""


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch) -> Path:
    """A `claude` on the PATH. Put the CSV it should write in draft.csv next to it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "claude"
    script.write_text(FAKE_CLAUDE.replace("PYTHON", sys.executable))
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


@pytest.fixture
def clip(tmp_path: Path, monkeypatch) -> Workspace:
    """A registered clip with its frames already extracted, so no test needs ffmpeg."""
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    ws = Workspace(tmp_path, "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=10.0, width=320, height=240, files=[source]))
    ws.frames_dir.mkdir()
    for n in range(FRAMES):
        (ws.frames_dir / f"{n}.jpg").write_bytes(b"jpeg")
    return ws


def test_a_good_draft_is_saved_as_a_draft_of_the_clip(clip, fake_claude):
    from scout_amador.cli.main import app
    from scout_amador.labels.store import LabelStore

    (fake_claude / "draft.csv").write_text("\n".join(GOOD) + "\n")

    result = CliRunner().invoke(app, ["draft", "clip1"])

    assert result.exit_code == 0, result.output
    drafts = LabelStore(clip.labels_dir).drafts()
    assert set(drafts) == {"opus56"}
    assert set(drafts["opus56"]["state"]) == {"detected", "inferred", "unavailable"}
