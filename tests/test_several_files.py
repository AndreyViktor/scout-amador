"""A game in several files: adding it, and reading its files as one timeline (T101, T102)."""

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
from scout_amador.video.probe import count_frames, probe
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


def shown(clip: Path) -> list[int]:
    """The number each picture of an encoded clip shows. H.264 blurs the edge of the square."""
    return [round(image[10:30, 10:30].mean() / 10) for _, image in read_frames(clip)]


def segments(source: Path, folder: Path, at: str) -> list[tuple[Path, int]]:
    """The video cut before the frames in `at`, without re-encoding the pictures."""
    split = ["-f", "segment", "-segment_frames", at, "-reset_timestamps", 1]
    ffmpeg("-i", source, "-c", "copy", *split, folder / "short%d.avi")
    return [(p, probe(p).frames) for p in sorted(folder.glob("short*.avi"))]


@pytest.mark.parametrize(
    ("first", "stop"),
    [
        (6, 10),  # inside one file
        (3, 8),  # across two
        (3, 14),  # across three
        (5, 11),  # exactly one file
        (11, 14),  # starts on a join
        (8, 11),  # ends on a join
        (20, 25),  # up to the end of the game, whose last file has one frame
        (0, 25),
    ],
)
def test_a_cut_of_short_files_has_exactly_the_frames_asked_for(video, tmp_path, libx264, first, stop):
    from scout_amador.video.encode import cut as cut_clip

    files = segments(video, tmp_path, "5,11,17,24")
    assert [n for _, n in files] == [5, 6, 6, 7, 1]
    cut_clip(files, tmp_path / "clip.mp4", first / 10, stop / 10)
    assert shown(tmp_path / "clip.mp4") == list(range(first, stop))


def test_a_time_between_frames_starts_on_the_next_one(cut, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    cut_clip([(cut[0], 13), (cut[1], 12)], tmp_path / "clip.mp4", 1.14, 1.51)
    assert shown(tmp_path / "clip.mp4") == [12, 13, 14, 15]


@pytest.mark.parametrize("rate", ["30000/1001", "30"])
def test_every_frame_can_start_and_end_a_cut_at_camera_rates(video, tmp_path, libx264, rate):
    from scout_amador.video.encode import cut as cut_clip

    fast, folder = tmp_path / "fast.avi", tmp_path / "parts"
    folder.mkdir()
    ffmpeg("-r", rate, "-i", video, "-c:v", "mjpeg", "-q:v", 2, fast)
    files, fps = segments(fast, folder, "13"), probe(fast).fps
    assert [n for _, n in files] == [13, 12]
    for first in range(24):
        stop = min(first + 3, 25)
        cut_clip(files, tmp_path / "clip.mp4", first / fps, stop / fps)
        assert shown(tmp_path / "clip.mp4") == list(range(first, stop))


def test_a_cut_outside_the_game_is_an_error(cut, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    with pytest.raises(ScoutError, match="no frames between"):
        cut_clip([(cut[0], 13), (cut[1], 12)], tmp_path / "clip.mp4", 2.5, 3)
    assert not (tmp_path / "clip.mp4").exists()


@pytest.fixture
def rising(video, tmp_path) -> list[tuple[Path, int]]:
    """The game in two files, with a tone of 400 + 400t Hz at time t."""
    source, folder = tmp_path / "rising.avi", tmp_path / "sound"
    folder.mkdir()
    tone = "aevalsrc='0.5*sin(2*PI*(400*t+200*t*t))':d=2.5:s=48000"
    ffmpeg("-i", video, "-f", "lavfi", "-i", tone, "-c:v", "copy", "-c:a", "pcm_s16le", source)
    # Each file is cut by time, so its sound starts and ends with its pictures.
    for name, span in {"a.avi": ["-t", 1.3], "b.avi": ["-ss", 1.3]}.items():
        ffmpeg("-i", source, *span, "-c:v", "mjpeg", "-q:v", 2, "-c:a", "pcm_s16le", folder / name)
    return [(folder / "a.avi", 13), (folder / "b.avi", 12)]


def tones(clip: Path) -> list[float | None]:
    """The strongest frequency in each tenth of a second, or None where it is silent."""
    cmd = ["ffmpeg", "-loglevel", "error", "-i", str(clip), "-ac", "1", "-ar", "48000", "-f", "s16le", "-"]
    pcm = np.frombuffer(subprocess.run(cmd, check=True, capture_output=True).stdout, np.int16).astype(float)
    out: list[float | None] = []
    for i in range(round(len(pcm) / 4800)):
        piece = pcm[i * 4800 : (i + 1) * 4800]
        peak = np.abs(np.fft.rfft(piece * np.hanning(len(piece)), 48000)).argmax()
        out.append(float(peak) if np.abs(piece).mean() > 100 else None)
    return out


def test_the_sound_of_a_cut_follows_the_game_across_the_join(rising, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    cut_clip(rising, tmp_path / "clip.mp4", 0.8, 2.0)
    assert shown(tmp_path / "clip.mp4") == list(range(8, 20))
    # The middle of each tenth. 0.1 s of shift would be 40 Hz.
    expected = [400 + 400 * (0.85 + i / 10) for i in range(12)]
    assert tones(tmp_path / "clip.mp4")[:12] == pytest.approx(expected, abs=12)


def video_start(path: Path) -> float:
    """When the first picture of a file comes, as ffprobe reads it."""
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=start_time"]
    done = subprocess.run([*cmd, "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return float(done.stdout.strip())


@pytest.fixture
def late_tone(video, tmp_path) -> Path:
    """The test video whose pictures start 0.3 s after a tone of 400 + 400t Hz at time t."""
    tone = "aevalsrc='0.5*sin(2*PI*(400*t+200*t*t))':d=3:s=48000"
    late = tmp_path / "late.mov"
    sound = ["-f", "lavfi", "-i", tone, "-itsoffset", 0.3, "-i", video]
    ffmpeg(*sound, "-map", "1:v", "-map", "0:a", "-c:v", "copy", "-c:a", "pcm_s16le", late)
    return late


def test_a_late_video_is_cut_on_its_frame_with_the_sound_of_those_frames(late_tone, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    assert video_start(late_tone) == pytest.approx(0.3, abs=0.02)  # the file really is late
    cut_clip(late_tone, tmp_path / "clip.mp4", 0.8, 2.0)
    assert shown(tmp_path / "clip.mp4") == list(range(8, 20))
    # The pictures start 0.3 s after the sound, so the tenth at 0.8 s of the game is the sound at 1.15 s.
    expected = [400 + 400 * (1.15 + i / 10) for i in range(12)]
    assert tones(tmp_path / "clip.mp4")[:12] == pytest.approx(expected, abs=12)


def test_a_part_of_one_frame_keeps_its_length(rising, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    clip = tmp_path / "clip.mp4"
    cut_clip(rising, clip, 1.2, 2.0)
    assert shown(clip) == list(range(12, 20))
    assert tones(clip)[:8] == pytest.approx([400 + 400 * (1.25 + i / 10) for i in range(8)], abs=12)
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time"]
    times = subprocess.run([*cmd, "-of", "csv=p=0", str(clip)], check=True, capture_output=True, text=True)
    seconds = [float(line.strip(",")) for line in times.stdout.split()]
    assert seconds == pytest.approx([i / 10 for i in range(8)], abs=0.001)


def test_sound_that_ends_before_the_pictures_does_not_move_the_next_file(rising, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    short, clip = tmp_path / "short.avi", tmp_path / "clip.mp4"
    ffmpeg("-i", rising[0][0], "-af", "atrim=end=1", "-c:v", "copy", "-c:a", "pcm_s16le", short)
    cut_clip([(short, 13), rising[1]], clip, 0.8, 2.0)
    assert tones(clip)[5:12] == pytest.approx([400 + 400 * (1.35 + i / 10) for i in range(7)], abs=12)
    # A part that lies wholly after the end of its file's sound.
    cut_clip([(short, 13), rising[1]], clip, 1.1, 2.0)
    assert shown(clip) == list(range(11, 20))
    assert tones(clip)[2:9] == pytest.approx([400 + 400 * (1.35 + i / 10) for i in range(7)], abs=12)


@pytest.mark.parametrize("silent", [0, 1])
def test_a_file_without_sound_is_silent_and_moves_nothing(rising, tmp_path, libx264, silent):
    from scout_amador.video.encode import cut as cut_clip

    mute = tmp_path / "mute.avi"
    ffmpeg("-i", rising[silent][0], "-an", "-c", "copy", mute)
    rising[silent] = (mute, rising[silent][1])
    cut_clip(rising, tmp_path / "clip.mp4", 0.8, 2.0)
    assert shown(tmp_path / "clip.mp4") == list(range(8, 20))
    heard = tones(tmp_path / "clip.mp4")[:12]
    loud = slice(0, 5) if silent else slice(5, 12)
    # AAC smears a little sound over the join, so the tenth next to it isn't checked for silence.
    far = heard[6:] if silent else heard[:4]
    assert far == [None] * len(far)
    expected = [400 + 400 * (0.85 + i / 10) for i in range(12)]
    assert heard[loud] == pytest.approx(expected[loud], abs=12)


def test_a_cut_of_files_without_sound_has_no_sound(cut, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip
    from scout_amador.video.probe import has_sound

    cut_clip([(cut[0], 13), (cut[1], 12)], tmp_path / "clip.mp4", 0.8, 2.0)
    assert not has_sound(tmp_path / "clip.mp4")


def test_label_frames_are_numbered_over_the_whole_clip(whole_game, cut_game):
    from scout_amador.pipeline.label import open_session

    for ws in (whole_game, cut_game):
        open_session(ws, None, lambda _: None)
    whole, parts = (
        {p.name: p.read_bytes() for p in ws.frames_dir.iterdir()} for ws in (whole_game, cut_game)
    )
    assert whole.keys() == {f"{n}.jpg" for n in range(25)}
    assert parts == whole


def test_a_cut_from_a_file_shorter_than_recorded_leaves_no_clip(cut, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    folder = tmp_path / "clips"
    with pytest.raises(ScoutError, match=r"12 frames instead of 14.*part0\.avi"):
        cut_clip([(cut[0], 15), (cut[1], 12)], folder / "clip.mp4", 0.5, 1.9)
    assert list(folder.iterdir()) == []


def test_label_frames_from_a_file_shorter_than_recorded_are_an_error(cut, tmp_path):
    from scout_amador.video.encode import extract_frames

    folder = tmp_path / "frames"
    folder.mkdir()
    (folder / "14.jpg").write_bytes(b"from an earlier try")
    with pytest.raises(ScoutError, match=r"part0\.avi gave 13 frames, but had 15"):
        extract_frames([(cut[0], 15), (cut[1], 12)], folder)


@pytest.fixture
def uneven(tmp_path) -> Path:
    """6 s at 30 fps without frame 60: a gap that `games add` accepts. The sound is a steady tone."""
    path = tmp_path / "uneven.mp4"
    pictures = ["-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=6"]
    sound = ["-f", "lavfi", "-i", "sine=d=6"]
    drop = ["-vf", "select='not(eq(n,60))'", "-fps_mode", "vfr"]
    ffmpeg(*pictures, *sound, *drop, "-c:v", "libx264", "-movflags", "+faststart", path)
    assert probe(path).frames == 179
    return path


def attack_table(*spans: tuple[float, float]) -> pl.DataFrame:
    from scout_amador.core.schemas import table

    rows = [
        {"clip": i, "start_s": a, "end_s": b, "goals": "left", "attacks": 1}
        for i, (a, b) in enumerate(spans, 1)
    ]
    return table("attack_clips", rows)


def test_a_game_with_a_dropped_frame_gets_all_its_clips(uneven, tmp_path, libx264):
    from scout_amador.pipeline.attacks import clip_name, write_clips

    ws = register(tmp_path / "data", "dot", uneven, "game")
    clips = attack_table((1.0, 3.0), (4.0, 5.0))
    assert write_clips(ws, clips, lambda _: None) == 2
    assert (ws.attacks_dir / "attacks.csv").exists()
    over_gap, after = (ws.attacks_dir / clip_name(c) for c in clips.iter_rows(named=True))
    assert [probe(p).frames for p in (over_gap, after)] == [59, 30]
    # The gap stays where it was, so the pictures after it are still in time with the sound.
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v",
        "-show_entries",
        "frame=pts_time",
        "-of",
        "csv=p=0",
    ]
    times = subprocess.run([*cmd, str(over_gap)], check=True, capture_output=True, text=True)
    seconds = [float(line.strip(",")) for line in times.stdout.split()]
    assert seconds == pytest.approx([n / 30 for n in range(60) if n != 30], abs=0.001)


def fast_video(path: Path, sound_s: float | None) -> Path:
    """30 fps, then a little faster: the last frame shows at 59.5 s, but by its number it is at 60 s."""
    times = "settb=1/90000,setpts='if(lt(N,900),N*3000,900*3000+(N-900)*2950)'"
    rate = ["-fps_mode", "vfr", "-enc_time_base", "1:90000", "-video_track_timescale", 90000]
    source = ["-f", "lavfi", "-i", "testsrc2=s=64x48:r=30:d=60"]
    tone = ["-f", "lavfi", "-i", f"sine=d={sound_s}"] if sound_s else []
    ffmpeg(*source, *tone, "-vf", times, *rate, "-c:v", "libx264", "-preset", "ultrafast", path)
    return path


@pytest.mark.parametrize("files", [1, 2])
@pytest.mark.parametrize("sound_s", [None, 59.5, 60])  # none, ending with the pictures, and after them
def test_a_clip_after_the_last_timestamp_does_not_stop_the_others(tmp_path, libx264, sound_s, files):
    from scout_amador.pipeline.attacks import write_clips
    from scout_amador.video.probe import has_sound

    path = fast_video(tmp_path / "fast.mp4", sound_s)
    assert has_sound(path) == bool(sound_s)
    videos, start = [path], 0
    if files == 2:  # an even file of 2 s comes first
        videos, start = [tmp_path / "even.mp4", path], 2
        ffmpeg("-i", path, "-t", 2, "-c:v", "libx264", videos[0])
    ws = register(tmp_path / "data", "dot", videos, "game")
    assert (ws.info.fps, ws.info.frames) == (30, 1800 + 30 * start)
    clips = attack_table((start + 59.8, start + 60.0), (start + 10.0, start + 11.0))
    assert write_clips(ws, clips, lambda _: None) == 2
    assert (ws.attacks_dir / "attacks.csv").exists()
    assert sorted(count_frames(p) for p in ws.attacks_dir.glob("*.mp4")) == [0, 30]


def test_a_clip_from_after_the_last_picture_of_a_file_into_the_next(tmp_path, libx264):
    from scout_amador.pipeline.attacks import write_clips

    fast, even = fast_video(tmp_path / "fast.mp4", 60), tmp_path / "even.mp4"
    ffmpeg("-i", fast, "-t", 2, "-c:v", "libx264", even)
    ws = register(tmp_path / "data", "dot", [fast, even], "game")
    assert write_clips(ws, attack_table((59.8, 61.0)), lambda _: None) == 1
    assert [count_frames(p) for p in ws.attacks_dir.glob("*.mp4")] == [30]


def test_a_clip_after_the_end_of_a_cut_off_file_with_sound_is_an_error(uneven, tmp_path, libx264):
    from scout_amador.video.encode import cut as cut_clip

    with open(uneven, "r+b") as f:
        f.truncate(uneven.stat().st_size // 2)
    with pytest.raises(ScoutError, match=r"uneven\.mp4 has \d+ frames, but had 179"):
        cut_clip([(uneven, 179)], tmp_path / "clips" / "clip.mp4", 5.5, 5.9)
    assert list((tmp_path / "clips").iterdir()) == []


def test_a_file_cut_off_after_it_was_added_leaves_no_clip(uneven, tmp_path, libx264):
    from scout_amador.pipeline.attacks import write_clips

    ws = register(tmp_path / "data", "dot", uneven, "game")
    with open(uneven, "r+b") as f:
        f.truncate(uneven.stat().st_size * 2 // 3)
    assert probe(uneven).frames == 179  # the header still says so
    with pytest.raises(ScoutError, match=r"uneven\.mp4 has \d+ frames, but had 179"):
        write_clips(ws, attack_table((1.0, 5.9)), lambda _: None)
    assert not list(ws.attacks_dir.glob("*.mp4"))
    assert not list(ws.attacks_dir.glob(".*"))


def test_label_frames_stop_at_the_recorded_number(video, tmp_path):
    from scout_amador.video.encode import extract_frames

    extract_frames([(video, 20)], tmp_path / "frames")
    assert {p.name for p in (tmp_path / "frames").iterdir()} == {f"{n}.jpg" for n in range(20)}
