"""`scout clip`: a clip for labelling, cut from a game at a constant 30 fps (T108)."""

import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.core.errors import ScoutError
from scout_amador.pipeline.register import register
from scout_amador.storage.workspace import Workspace
from scout_amador.video.probe import has_sound, probe
from scout_amador.video.reader import read_frames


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


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", *map(str, args)], check=True)


def add(root: Path, *videos: Path) -> Workspace:
    return register(root, "dot", list(videos), "game")


def shown(ws: Workspace) -> list[int]:
    """The number each picture of the test video shows."""
    return [round(image[10:30, 10:30].mean() / 10) for _, image in read_frames(ws.videos())]


def numbered(path: Path, rate: str, frames: int) -> Path:
    """A video whose pictures show their own number: ten blocks, one per bit, white for 1."""
    plain = path.with_name("plain.avi")
    writer = cv2.VideoWriter(str(plain), cv2.VideoWriter_fourcc(*"MJPG"), 30, (160, 32))
    for n in range(frames):
        bits = np.array([n >> b & 1 for b in range(10)], np.uint8) * 255
        writer.write(cv2.cvtColor(np.tile(np.repeat(bits, 16), (32, 1)), cv2.COLOR_GRAY2BGR))
    writer.release()
    codec = ["mjpeg"] if path.suffix == ".avi" else ["libx264", "-pix_fmt", "yuv420p"]
    ffmpeg("-r", rate, "-i", plain, "-c:v", *codec, path)
    return path


def numbers(ws: Workspace) -> list[int]:
    pictures = (
        image[8:24].mean(axis=(0, 2)).reshape(10, 16)[:, 4:12] for _, image in read_frames(ws.videos())
    )
    return [sum(1 << b for b, block in enumerate(p) if block.mean() > 127) for p in pictures]


def late(path: Path, game: Path) -> Path:
    """The game's pictures 0.1 s after its sound, which starts at 0 s, as a late video starts."""
    audio = "pcm_s16le" if path.suffix == ".avi" else "aac"
    sound = ["-f", "lavfi", "-i", "sine=d=5", "-itsoffset", 0.1, "-i", game]
    ffmpeg(*sound, "-map", "1:v", "-map", "0:a", "-c:v", "copy", "-c:a", audio, path)
    return path


def video_start(path: Path) -> float:
    """When the first picture of a file comes, as ffprobe reads it."""
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=start_time"]
    done = subprocess.run([*cmd, "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return float(done.stdout.strip())


@pytest.fixture
def halves(video, tmp_path) -> list[Path]:
    """The test video in two files, split at frame 13 without re-encoding."""
    split = ["-f", "segment", "-segment_frames", 13, "-reset_timestamps", 1]
    ffmpeg("-i", video, "-c", "copy", *split, tmp_path / "half%d.avi")
    return [tmp_path / "half0.avi", tmp_path / "half1.avi"]


def test_a_clip_is_30_fps_without_sound_and_keeps_the_speed_of_the_game(video, tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    loud = tmp_path / "loud.avi"
    ffmpeg("-i", video, "-f", "lavfi", "-i", "sine=d=2.5", "-c:v", "copy", "-c:a", "pcm_s16le", loud)
    assert has_sound(loud)
    add(tmp_path, loud)
    clip = cut_clip(tmp_path, "dot", 0.4, 0.9)
    path, frames = clip.videos()[0]
    info = probe(path)
    assert (info.fps, info.constant_rate, info.frames, frames) == (30, True, 27, 27)
    assert not has_sound(path)
    assert shown(clip) == [n for n in range(4, 13) for _ in range(3)]


def test_fifteen_seconds_at_the_camera_rate_repeat_and_miss_no_frame(tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    game = add(tmp_path, numbered(tmp_path / "game.mp4", "30000/1001", 480))
    clip = cut_clip(tmp_path, "dot", 20 / game.info.fps, 15)
    assert numbers(clip) == list(range(20, 470))


@pytest.mark.parametrize("name", ["game.mp4", "game.avi"])  # an AVI counts time in whole frames
@pytest.mark.parametrize(("rate", "step"), [("30", 1), ("60", 2), ("90", 3), ("120", 4)])
def test_a_faster_game_starts_on_its_frame_and_keeps_its_speed(tmp_path, name, rate, step):
    from scout_amador.pipeline.clip import cut_clip

    add(tmp_path, numbered(tmp_path / name, rate, 100))
    clip = cut_clip(tmp_path, "dot", 7 / float(rate), 0.5)
    assert numbers(clip) == list(range(7, 7 + 15 * step, step))


def test_every_frame_of_a_camera_rate_game_can_start_a_clip(tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    game = add(tmp_path, numbered(tmp_path / "game.mp4", "30000/1001", 25))
    for first in range(23):
        clip = cut_clip(tmp_path, "dot", first / game.info.fps, 0.1)
        assert clip.id == f"dot-{first:06d}"
        assert numbers(clip) == [first, first + 1, first + 2]


@pytest.fixture
def late_halves(tmp_path) -> list[Path]:
    """The numbered game in two files, split at frame 25, each with its pictures 0.1 s after its sound."""
    game = numbered(tmp_path / "game.avi", "30000/1001", 60)
    split = ["-f", "segment", "-segment_frames", 25, "-reset_timestamps", 1]
    ffmpeg("-i", game, "-c", "copy", *split, tmp_path / "part%d.avi")
    return [late(tmp_path / f"late{n}.mp4", tmp_path / f"part{n}.avi") for n in (0, 1)]


@pytest.mark.parametrize("first", [0, 1, 50, 105])
def test_a_clip_starts_on_its_frame_when_the_video_starts_late(tmp_path, first):
    from scout_amador.pipeline.clip import cut_clip

    late_file = late(tmp_path / "late.mp4", numbered(tmp_path / "game.mp4", "30000/1001", 120))
    assert video_start(late_file) == pytest.approx(0.1, abs=0.02)  # the file really is late
    game = add(tmp_path, late_file)
    clip = cut_clip(tmp_path, "dot", first / game.info.fps, 0.5)
    assert clip.id == f"dot-{first:06d}"
    assert numbers(clip) == list(range(first, first + 15))


def test_the_delay_of_a_video_counts_from_the_start_of_its_file(tmp_path):
    from scout_amador.video.probe import video_delay

    game = numbered(tmp_path / "game.mp4", "30000/1001", 30)
    assert video_delay(game) == 0
    assert video_delay(late(tmp_path / "late.mp4", game)) == pytest.approx(0.1, abs=0.001)
    shifted = tmp_path / "shifted.mp4"  # without sound: the whole file starts at 0.1 s
    ffmpeg("-itsoffset", 0.1, "-i", game, "-c", "copy", shifted)
    assert video_start(shifted) == pytest.approx(0.1, abs=0.02)
    assert video_delay(shifted) == 0
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    with pytest.raises(ScoutError, match=r"broken\.mp4"):
        video_delay(broken)


def test_a_clip_across_the_join_of_two_late_files_starts_on_its_frame(late_halves, tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    assert [video_start(p) for p in late_halves] == pytest.approx([0.1, 0.1], abs=0.02)
    game = add(tmp_path, *late_halves)
    clip = cut_clip(tmp_path, "dot", 20 / game.info.fps, 0.5)
    assert clip.id == "dot-000020"
    assert numbers(clip) == list(range(20, 35))  # across the join at frame 25


def test_a_clip_says_which_game_and_when_its_first_frame_is(video, tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    game = add(tmp_path, video)
    clip = cut_clip(tmp_path, "dot", 0.55, 0.2)
    assert clip.info.kind == "clip"
    assert clip.info.cut_from.game == "dot"
    assert clip.info.cut_from.start_s == pytest.approx(0.6)  # the frame's own time, not the time typed
    assert round(clip.info.cut_from.start_s * game.info.fps) == shown(clip)[0] == 6
    assert game.info.cut_from is None


def test_a_game_json_from_before_clips_had_an_origin_still_opens(tmp_path):
    folder = tmp_path / "games" / "old"
    folder.mkdir(parents=True)
    (folder / "game.json").write_text(
        '{"id": "old", "kind": "clip", "fps": 30.0, "width": 320, "height": 240,'
        ' "files": [{"path": "source.mp4", "frames": 40, "fingerprint": "abc"}]}'
    )
    assert Workspace.open(tmp_path, "old").info.cut_from is None


@pytest.mark.parametrize(
    ("at", "seconds", "expected"),
    [
        (1.0, 0.8, range(10, 18)),  # across the join at frame 13
        (1.2, 0.2, range(12, 14)),  # one frame on each side
        (1.5, 0.5, range(15, 20)),  # wholly in the second file
        (1.3, 1.2, range(13, 25)),  # from the join to the end of the game
        (0.0, 2.5, range(25)),
    ],
)
def test_time_counts_over_all_the_files_of_a_game(halves, tmp_path, at, seconds, expected):
    from scout_amador.pipeline.clip import cut_clip

    add(tmp_path, *halves)
    assert shown(cut_clip(tmp_path, "dot", at, seconds)) == [n for n in expected for _ in range(3)]


@pytest.mark.parametrize(
    ("game", "at", "seconds", "message"),
    [
        ("other", 0, 1, "no game 'other'"),
        ("dot", -0.00001, 1, "bad start"),
        ("dot", math.nan, 1, "bad start"),
        ("dot", math.inf, 1, "bad start"),
        ("dot", 0, 0, "bad length"),
        ("dot", 0, 0.01, "bad length"),
        ("dot", 0, -1, "bad length"),
        ("dot", 0, math.nan, "bad length"),
        ("dot", 0, math.inf, "bad length"),
        ("dot", 1.5, 1 + 1 / 30, "would end at 2.600 s, but the video ends at 2.500 s"),
        ("dot", 99, 1, "would end at"),
    ],
)
def test_a_bad_request_is_refused_and_adds_nothing(video, tmp_path, game, at, seconds, message):
    from scout_amador.pipeline.clip import cut_clip

    add(tmp_path, video)
    with pytest.raises(ScoutError, match=message):
        cut_clip(tmp_path, game, at, seconds)
    assert Workspace.ids(tmp_path) == ["dot"]


def test_the_command_refuses_a_clip_after_the_end(video, tmp_path, monkeypatch):
    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    add(tmp_path, video)
    result = CliRunner().invoke(app, ["clip", "dot", "--at", "2", "--seconds", "1"])
    assert isinstance(result.exception, ScoutError)
    assert Workspace.ids(tmp_path) == ["dot"]


@pytest.mark.parametrize("at", [2.0, 2.6])  # partly and wholly after the frames the file really has
def test_a_source_shorter_than_recorded_is_named_and_adds_nothing(video, tmp_path, at):
    from scout_amador.pipeline.clip import cut_clip

    path = add(tmp_path, video).dir / "game.json"
    path.write_text(path.read_text().replace('"frames": 25', '"frames": 40'))
    with pytest.raises(ScoutError, match=r"dot\.avi has 25 frames, but had 40"):
        cut_clip(tmp_path, "dot", at, 1)
    assert Workspace.ids(tmp_path) == ["dot"]


def test_an_existing_clip_is_refused_and_stays_as_it_was(video, tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    add(tmp_path, video)
    clip = cut_clip(tmp_path, "dot", 0.5, 0.5)
    before = {p.name: p.read_bytes() for p in clip.dir.iterdir()}
    assert before.keys() == {"game.json", "source.mp4"}
    with pytest.raises(ScoutError, match="already exists"):
        cut_clip(tmp_path, "dot", 0.5, 1)
    assert {p.name: p.read_bytes() for p in clip.dir.iterdir()} == before


def test_a_folder_left_by_an_interrupted_run_does_not_block_the_clip(video, tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    add(tmp_path, video)
    left = tmp_path / "games" / "dot-000005"
    left.mkdir()
    (left / "source.mp4").write_bytes(b"half a file")
    assert shown(cut_clip(tmp_path, "dot", 0.5, 0.1)) == [5, 5, 5]


def test_a_game_with_an_odd_size_loses_one_pixel(video, tmp_path):
    from scout_amador.pipeline.clip import cut_clip

    odd = tmp_path / "odd.avi"
    ffmpeg("-i", video, "-vf", "crop=319:239:0:0:exact=1,format=yuvj444p", "-c:v", "mjpeg", "-q:v", 2, odd)
    assert (add(tmp_path, odd).info.width, probe(odd).height) == (319, 239)
    clip = cut_clip(tmp_path, "dot", 0.5, 0.1)
    assert (clip.info.width, clip.info.height) == (318, 238)
    assert shown(clip) == [5, 5, 5]
