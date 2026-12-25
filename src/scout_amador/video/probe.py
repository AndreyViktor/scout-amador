"""Read a video's properties with ffprobe."""

import json
import subprocess
from fractions import Fraction
from pathlib import Path

from pydantic import BaseModel

from scout_amador.core.errors import ScoutError


class VideoInfo(BaseModel):
    width: int
    height: int
    fps: float
    frames: int
    constant_rate: bool

    @property
    def duration_s(self) -> float:
        return self.frames / self.fps


def probe(path: Path) -> VideoInfo:
    if not path.exists():
        raise ScoutError(f"no such video: {path}")
    fields = "width,height,r_frame_rate,avg_frame_rate,nb_frames"
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", f"stream={fields}"]
    try:
        done = subprocess.run([*cmd, "-of", "json", str(path)], check=True, capture_output=True, text=True)
        s = json.loads(done.stdout)["streams"][0]
        nominal, average = Fraction(s["r_frame_rate"]), Fraction(s["avg_frame_rate"])
        frames = int(s["nb_frames"])
    except FileNotFoundError as e:
        raise ScoutError("ffprobe not found; install ffmpeg") from e
    except (subprocess.CalledProcessError, KeyError, IndexError, ValueError, ZeroDivisionError) as e:
        raise ScoutError(f"cannot read video properties of {path}") from e
    return VideoInfo(
        width=s["width"],
        height=s["height"],
        fps=float(nominal),
        frames=frames,
        constant_rate=abs(float(nominal - average)) < 0.01 * float(nominal),
    )


def has_sound(path: Path) -> bool:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index",
        "-of",
        "csv=p=0",
    ]
    done = subprocess.run([*cmd, str(path)], capture_output=True, text=True)
    if done.returncode:
        raise ScoutError(f"cannot read the streams of {path}: {done.stderr.strip()}")
    return bool(done.stdout.strip())


def video_delay(path: Path) -> float:
    """How many seconds after the start of the file its first picture comes: above 0 if sound comes first.

    Frames are counted from the first picture, but ffmpeg's `-ss` counts from the start of the file.
    """
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0"]
    fields = ["-show_entries", "stream=start_time:format=start_time", "-of", "json"]
    done = subprocess.run([*cmd, *fields, str(path)], capture_output=True, text=True)
    if done.returncode:
        raise ScoutError(f"cannot read when the video of {path} starts: {done.stderr.strip()}")
    found = json.loads(done.stdout)
    starts = [part.get("start_time") for part in (*found["streams"], found["format"])]
    if len(starts) < 2 or None in starts:  # not every format says when it starts
        return 0.0
    return float(starts[0]) - float(starts[1])


def count_frames(path: Path) -> int:
    """Count the frames by reading the whole file. `probe` trusts the header, which a cut-off file keeps."""
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets"]
    fields = ["-show_entries", "stream=nb_read_packets", "-of", "json"]
    done = subprocess.run([*cmd, *fields, str(path)], capture_output=True, text=True)
    if done.returncode:
        raise ScoutError(f"cannot count the frames of {path}: {done.stderr.strip()}")
    # A video without a single frame may have no stream at all.
    return sum(int(s.get("nb_read_packets", 0)) for s in json.loads(done.stdout)["streams"])
