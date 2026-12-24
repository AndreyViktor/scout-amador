"""A game in several files: the order given, and detection over one timeline (T101)."""

import subprocess
from pathlib import Path

import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.detection.base import Detections
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.storage.workspace import Workspace

SETTINGS = {
    "detect": {
        "chunk_seconds": 1.0,
        "motion": {"min_area": 1, "min_side": 1, "max_area": 9999, "max_side": 99},
    }
}


class FakeDetector:
    """One person standing still, and a ball wherever the frame's brightness says."""

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        x = 60 + 8 * n
        boxes = np.array([[100, 80, 130, 160], [x - 4, 116, x + 4, 124]], float)
        return Detections(boxes, np.array([0.9, 0.5]), np.array([True, False]), np.array([False, True]))

    def describe(self):
        return {"model": "fake"}


@pytest.fixture
def cut(video: Path, tmp_path: Path) -> tuple[Path, Path]:
    """The test video cut at frame 13, without re-encoding: the two files hold the same pictures."""
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(video),
            "-c",
            "copy",
            "-f",
            "segment",
            "-segment_frames",
            "13",
            "-reset_timestamps",
            "1",
            str(tmp_path / "part%d.avi"),
        ],
        check=True,
    )
    return tmp_path / "part0.avi", tmp_path / "part1.avi"


def stage_tables(ws: Workspace) -> dict[str, pl.DataFrame]:
    out = {}
    for stage, run in latest_runs(ws).items():
        names = {p.stem for p in run.glob("*.parquet")} | {p.name for p in run.iterdir() if p.is_dir()}
        for name in names:
            out[f"{stage}/{name}"] = read_table(run, name)
    return out


def test_games_add_keeps_the_files_in_the_order_given(cut, tmp_path, monkeypatch):
    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    first, second = cut
    result = CliRunner().invoke(app, ["games", "add", "dot", str(second), str(first)])
    assert result.exit_code == 0, result.output
    info = Workspace.open(tmp_path / "data", "dot").info
    assert [Path(f.path).name for f in info.files] == ["part1.avi", "part0.avi"]
    assert [f.frames for f in info.files] == [12, 13]
    assert info.frames == 25


@pytest.mark.parametrize("every", [1, 3])
def test_a_video_cut_in_two_gives_the_same_tables(video, cut, tmp_path, monkeypatch, every):
    from scout_amador.cli.main import app

    monkeypatch.setattr(detect, "make_detector", lambda *a: FakeDetector())
    tables = {}
    for name, files in {"whole": [video], "cut": list(cut)}.items():
        # The same game id in both data folders, so the tables can be compared as they are.
        monkeypatch.setenv("SCOUT_DATA", str(tmp_path / name))
        result = CliRunner().invoke(app, ["games", "add", "dot", *map(str, files)])
        assert result.exit_code == 0, result.output
        ws = Workspace.open(tmp_path / name, "dot")
        run_pipeline(DEFAULT_STAGES, ws, load_config(SETTINGS, {"detect": {"every": every}}))
        tables[name] = stage_tables(ws)
    # Equal empty tables would pass the comparison below, so the whole game must have rows.
    assert tables["whole"]["ball/ball"].height > 0
    assert tables["whole"]["players/tracklets"].height > 0
    assert tables["cut"].keys() == tables["whole"].keys()
    for key, df in tables["whole"].items():
        assert tables["cut"][key].equals(df), key
