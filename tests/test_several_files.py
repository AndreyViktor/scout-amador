"""A game in several files: adding it, and reading its files as one timeline (T101)."""

import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.detection.base import Detections
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.storage.workspace import Workspace, fingerprint
from scout_amador.video.probe import probe
from scout_amador.video.reader import read_frames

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


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", *map(str, args)], check=True)


@pytest.fixture
def whole_game(video, tmp_path) -> Workspace:
    return register(tmp_path / "whole", "dot", video, "clip")


@pytest.fixture
def cut_game(cut, tmp_path) -> Workspace:
    return register(tmp_path / "cut", "dot", cut, "clip")


def numbers(frames) -> list[tuple[int, int]]:
    """Each frame's number, and the number its picture shows."""
    return [(n, round(image[10, 10].mean() / 10)) for n, image in frames]


def test_copies_get_a_name_each_and_keep_their_fingerprint(cut, tmp_path):
    ws = register(tmp_path / "data", "dot", cut, "game", copy=True)
    assert [f.path for f in ws.info.files] == ["source-1.avi", "source-2.avi"]
    assert [f.fingerprint for f in ws.info.files] == [fingerprint(p) for p in cut]
    for path in cut:
        path.unlink()
    assert numbers(read_frames(ws.videos())) == [(n, n) for n in range(25)]


def test_one_copied_file_keeps_its_plain_name(video, tmp_path):
    ws = register(tmp_path / "data", "dot", video, "game", copy=True)
    assert [f.path for f in ws.info.files] == ["source.avi"]


@pytest.mark.parametrize("every", [1, 3])
def test_any_range_has_the_numbers_of_the_game(video, tmp_path, every):
    # Short files, so a range can cover three of them. Most start on a frame that 3 doesn't divide.
    segments = ["-f", "segment", "-segment_frames", "5,11,17,24", "-reset_timestamps", 1]
    ffmpeg("-i", video, "-c", "copy", *segments, tmp_path / "short%d.avi")
    files = [(p, probe(p).frames) for p in sorted(tmp_path.glob("short*.avi"))]
    assert [n for _, n in files] == [5, 6, 6, 7, 1]
    for start in range(25):
        for stop in range(start, 26):
            expected = [(n, n) for n in range(start, stop) if n % every == 0]
            assert numbers(read_frames(files, start, stop, every)) == expected, (start, stop)
    assert len(list(read_frames(files))) == 25


def test_goal_marking_shows_a_frame_of_a_later_file(whole_game, cut_game):
    from scout_amador.pipeline.goals import open_goals

    whole, parts = (open_goals(ws, load_config(), 1.5).jpeg for ws in (whole_game, cut_game))
    assert parts == whole
    shown = cv2.imdecode(np.frombuffer(parts, np.uint8), cv2.IMREAD_COLOR)
    assert round(shown[10, 10].mean() / 10) == 15
    with pytest.raises(ScoutError, match="between 0 and 2 seconds"):
        open_goals(cut_game, load_config(), 2.5)


def test_the_overlay_is_the_same_over_several_files(whole_game, cut_game, tmp_path, monkeypatch):
    from scout_amador.pipeline import overlay

    images: list[np.ndarray] = []

    class KeepImages:
        def __init__(self, *a):
            images.clear()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def write(self, image):
            images.append(image.copy())

    monkeypatch.setattr(overlay, "H264Writer", KeepImages)
    monkeypatch.setattr(detect, "make_detector", lambda *a: FakeDetector())
    config, drawn = load_config(SETTINGS), {}
    for name, ws in {"whole": whole_game, "cut": cut_game}.items():
        run_pipeline(DEFAULT_STAGES, ws, config)
        for span in ((0.0, None), (1.0, 1.6), (1.5, 2.0)):
            overlay.render_overlay(ws, config, tmp_path / "out.mp4", *span)
            drawn[name, span] = list(images)
    for span, count in {(0.0, None): 25, (1.0, 1.6): 6, (1.5, 2.0): 5}.items():
        assert len(drawn["whole", span]) == len(drawn["cut", span]) == count
        for a, b in zip(drawn["whole", span], drawn["cut", span], strict=True):
            assert np.array_equal(a, b)


@pytest.mark.parametrize("copy", [False, True])
@pytest.mark.parametrize("problem", ["size", "rate", "uneven", "twice", "missing"])
def test_files_that_do_not_belong_together_are_refused(video, tmp_path, problem, copy):
    bad = tmp_path / "bad.avi"
    if problem == "size":
        ffmpeg("-i", video, "-vf", "scale=160:120", "-c:v", "mjpeg", bad)
    elif problem == "rate":
        ffmpeg("-r", 12, "-i", video, "-c:v", "mjpeg", bad)
    elif problem == "uneven":
        bad = tmp_path / "bad.mp4"
        late = "setpts='if(lt(N,12),N,N*3)/10/TB'"
        ffmpeg("-i", video, "-vf", late, "-fps_mode", "vfr", "-c:v", "mpeg4", bad)
    elif problem == "twice":
        shutil.copyfile(video, bad)
    message = {
        "size": "bad.avi is 160x120",
        "rate": "bad.avi has 12 fps",
        "uneven": "bad.mp4 has an uneven frame rate",
        "twice": "bad.avi is the same video as dot.avi",
        "missing": "no such video: .*bad.avi",
    }[problem]
    with pytest.raises(ScoutError, match=message):
        register(tmp_path / "data", "dot", [video, bad], "game", copy)
    assert not (tmp_path / "data").exists()


def test_a_missing_file_is_named(cut, cut_game):
    cut[1].unlink()
    with pytest.raises(ScoutError, match=r"part1\.avi"):
        cut_game.videos()


@pytest.mark.parametrize("start", [0, 12, 14])
def test_a_file_shorter_than_recorded_is_an_error_and_not_a_shift(cut, start):
    seen = []
    with pytest.raises(ScoutError, match=r"part0\.avi, which had 15 frames"):
        for n, image in read_frames([(cut[0], 15), (cut[1], 12)], start):
            seen.append((n, round(image[10, 10].mean() / 10)))
    assert seen == [(n, n) for n in range(start, 13)]


@pytest.fixture
def libx264(monkeypatch):
    """The Mac's encoder is blocked in the sandbox, so the clip tests use libx264 everywhere."""
    from scout_amador.video import encode

    monkeypatch.setattr(encode, "_h264", lambda: ["-c:v", "libx264", "-crf", "23"])


def test_a_clip_across_the_join_has_the_frames_of_the_game(cut_game, libx264, monkeypatch):
    from scout_amador.pipeline.attacks import find_attacks, write_clips

    monkeypatch.setattr(detect, "make_detector", lambda *a: FakeDetector())
    goal = [[180, 60], [260, 60], [260, 180], [180, 180]]  # the ball is inside from 1.5 s
    config = load_config(
        {
            "detect": {"chunk_seconds": 1.0},
            "attacks": {
                "goals": {"right": goal},
                "looks_per_second": 5,
                "max_ball_size": 0.05,
                "margin": 0,
                "before_s": 0.5,
                "after_s": 0.2,
            },
        }
    )
    clips = find_attacks(cut_game, config, lambda _: None)
    assert write_clips(cut_game, clips, lambda _: None) == 1
    clip = cut_game.attacks_dir / "0001_00m01s_right.mp4"
    # The clip runs from 1.1 s to 2.5 s, so it has game frames 11 to 24, across frame 13 where the join is.
    shown = [(n, round(image[10:30, 10:30].mean() / 10)) for n, image in read_frames(clip)]
    assert shown == [(i, 11 + i) for i in range(14)]
