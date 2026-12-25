"""Write H.264 video and frame images with ffmpeg."""

import math
import subprocess
import sys
from pathlib import Path

import numpy as np

from scout_amador.core.errors import ScoutError

from .probe import count_frames, has_sound, probe, video_delay
from .reader import Video


def _run(args: list[str]) -> None:
    done = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], capture_output=True, text=True)
    if done.returncode:
        raise ScoutError(f"ffmpeg failed: {done.stderr.strip()}")


def _files(video: Video) -> list[tuple[Path, int]]:
    return [(video, probe(video).frames)] if isinstance(video, Path) else list(video)


def extract_frames(video: Video, out_dir: Path) -> None:
    """Save every frame as <frame number>.jpg, counted from 0 over all the files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    offset = 0
    for path, frames in _files(video):
        images = [out_dir / f"{n}.jpg" for n in range(offset, offset + frames)]
        for image in images:  # one left by an earlier try would hide a missing frame
            image.unlink(missing_ok=True)
        numbering = ["-fps_mode", "passthrough", "-start_number", str(offset), "-frames:v", str(frames)]
        _run(["-i", str(path), *numbering, "-q:v", "2", str(out_dir / "%d.jpg")])
        found = sum(image.exists() for image in images)
        if found != frames:
            raise ScoutError(f"{path} gave {found} frames, but had {frames} when the game was added")
        offset += frames


#: The constant frame rate of clips for labelling (ADR-009).
STEADY_FPS = 30
_STEADY = ["-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p"]


def to_constant_rate(video: Path, out: Path, fps: int = STEADY_FPS) -> None:
    """Re-encode at a constant frame rate and high quality, without sound."""
    _run(["-i", str(video), "-an", "-vf", f"fps={fps}", *_STEADY, str(out)])


def _h264() -> list[str]:
    """The hardware encoder on a Mac, libx264 elsewhere."""
    if sys.platform == "darwin":
        return ["-c:v", "h264_videotoolbox", "-q:v", "60"]
    return ["-c:v", "libx264", "-crf", "23"]


#: yuv420p needs even dimensions.
_EVEN = "crop=trunc(iw/2)*2:trunc(ih/2)*2"
_PLAYABLE = ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]


def _parts(files: list[tuple[Path, int]], first: int, stop: int) -> list[tuple[Path, int, int]]:
    """The files that hold frames first to stop - 1, each with its own first and stop."""
    out, offset = [], 0
    for path, frames in files:
        a, b = max(first - offset, 0), min(stop - offset, frames)
        if a < b:
            out.append((path, a, b))
        offset += frames
    return out


def frame_at(time_s: float, fps: float) -> int:
    """The first frame at or after a time."""
    # The small margin is for a time that came from a frame number and lands a hair off it.
    return math.ceil(time_s * fps - 0.001)


def _read(path: Path, first: int, stop: int, fps: float) -> list[str]:
    """The ffmpeg arguments that read frames first to stop - 1 of a file."""
    # A millisecond early at both ends, so rounding can't lose the first frame or let frame `stop` in.
    early = video_delay(path) - 0.001
    start, end = max(0.0, first / fps + early), stop / fps + early
    return ["-ss", f"{start:.6f}", "-t", f"{end - start:.6f}", "-i", str(path)]


def _join(parts: list[tuple[Path, int, int]], fps: float) -> list[str]:
    """The ffmpeg arguments that read the parts and join them, with silence for a part without sound.

    Pictures and sound are joined apart, each part with its exact length. Joined together, ffmpeg guesses
    the length from the gap between frames, and a part of one frame has none. The joined pictures are spaced
    evenly. A single part keeps its own times, so a gap in an uneven file doesn't move pictures off the sound.
    It may also have no pictures at all, after the last one of an uneven file. ffmpeg accepts that from plain
    filters, but not from a filter graph.
    """
    sound = [has_sound(path) for path, _, _ in parts]
    n, inputs, graph = len(parts), [], []
    encode_sound = ["-c:a", "aac", "-b:a", "128k"]
    for i, (path, a, b) in enumerate(parts):
        inputs += _read(path, a, b, fps)
        exact = f"atrim=end={(b - a) / fps:.6f}"
        if n == 1:
            heard = ["-map", "0:a:0", "-af", f"apad,{exact}", *encode_sound] if sound[0] else []
            return [*inputs, "-map", "0:v:0", "-vf", _EVEN, *heard]
        source = f"[{i}:a:0]apad," if sound[i] else "anullsrc=r=48000,"
        graph.append(f"{source}{exact}[a{i}]")
    pictures = "".join(f"[{i}:v:0]" for i in range(n))
    video = f"{pictures}concat=n={n},setpts=N/{fps}/TB,{_EVEN}[v]"
    if not any(sound):
        return [*inputs, "-filter_complex", video, "-map", "[v]"]
    audio = "".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]"
    streams = ["-map", "[v]", "-map", "[a]", *encode_sound]
    return [*inputs, "-filter_complex", ";".join([video, *graph, audio]), *streams]


def _check_lengths(files: list[tuple[Path, int]], found: int, expected: int) -> None:
    for path, frames in files:
        now = count_frames(path)
        if now < frames:
            raise ScoutError(
                f"the clip has {found} frames instead of {expected}: "
                f"{path} has {now} frames, but had {frames} when the game was added"
            )


def cut(video: Video, out: Path, start_s: float, end_s: float) -> None:
    """Save the frames from start_s up to, but not including, end_s, with their sound if there is any.

    Several files are one timeline, as in `read_frames`. Re-encoded, so it starts on the exact frame.
    """
    files = _files(video)
    fps = probe(files[0][0]).fps
    first, stop = frame_at(start_s, fps), frame_at(end_s, fps)
    parts = _parts(files, first, stop)
    if not parts:
        raise ScoutError(f"no frames between {start_s:.3f} and {end_s:.3f} s")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.stem}.part{out.suffix}")  # an interrupted cut never looks finished
    try:
        _run([*_join(parts, fps), *_h264(), *_PLAYABLE, str(tmp)])
        expected, found = sum(b - a for _, a, b in parts), count_frames(tmp)
        if found != expected:  # normal in a slightly uneven file, unless the file lost frames
            _check_lengths([f for f in files if f[0] in {path for path, _, _ in parts}], found, expected)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)


def cut_steady(video: Video, out: Path, first: int, count: int) -> None:
    """Save `count` frames at STEADY_FPS, starting on frame `first` of the video, without sound.

    The clip keeps the speed of the video, so frames repeat or are left out when the rates differ.
    """
    files = _files(video)
    fps = probe(files[0][0]).fps
    stop, total = first + frame_at(count / STEADY_FPS, fps), sum(n for _, n in files)
    if stop > total:
        raise ScoutError(
            f"the clip would end at {stop / fps:.3f} s, but the video ends at {total / fps:.3f} s"
        )
    parts = _parts(files, first, stop)
    n = len(parts)
    inputs = [arg for path, a, b in parts for arg in _read(path, a, b, fps)]
    # The fps filter shows the last frame that rounds to each tick. Above twice the clip's rate the second
    # frame would round to the first tick too, so all of them are moved just enough to prevent it.
    late = max(0.0, 0.51 / STEADY_FPS - 1 / fps)
    times = "PTS-STARTPTS" if n == 1 else f"N/{fps}/TB"  # joined, evenly spaced, as in `_join`
    joined = "".join(f"[{i}:v:0]" for i in range(n)) + (f"concat=n={n}," if n > 1 else "")
    # AVTB is fine enough for the move: some files count time in whole frames.
    steady = f"{joined}settb=AVTB,setpts={times}+{late:.6f}/TB,fps={STEADY_FPS}:start_time=0,{_EVEN}[v]"
    _run([*inputs, "-filter_complex", steady, "-map", "[v]", "-frames:v", str(count), *_STEADY, str(out)])
    found = count_frames(out)
    if found != count:
        _check_lengths([f for f in files if f[0] in {path for path, _, _ in parts}], found, count)
        raise ScoutError(f"the clip has {found} frames instead of {count}: is the video's frame rate uneven?")


class H264Writer:
    """Pipe BGR frames straight into ffmpeg; uses the hardware encoder on a Mac."""

    def __init__(self, path: Path, width: int, height: int, fps: float):
        source = ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
        self._process = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", *source, "-vf", _EVEN, *_h264(), *_PLAYABLE, str(path)],
            stdin=subprocess.PIPE,
        )

    def __enter__(self) -> "H264Writer":
        return self

    def write(self, image: np.ndarray) -> None:
        self._process.stdin.write(np.ascontiguousarray(image).data)

    def __exit__(self, *exc) -> None:
        self._process.stdin.close()
        if self._process.wait() and exc[0] is None:
            raise ScoutError("ffmpeg failed while writing the video")
