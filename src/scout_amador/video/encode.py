"""Write H.264 video and frame images with ffmpeg."""

import subprocess
import sys
from pathlib import Path

import numpy as np

from scout_amador.core.errors import ScoutError


def _run(args: list[str]) -> None:
    done = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], capture_output=True, text=True)
    if done.returncode:
        raise ScoutError(f"ffmpeg failed: {done.stderr.strip()}")


def extract_frames(video: Path, out_dir: Path) -> None:
    """Save every frame as <frame number>.jpg, counted from 0."""
    out_dir.mkdir(parents=True, exist_ok=True)
    numbering = ["-fps_mode", "passthrough", "-start_number", "0", "-q:v", "2"]
    _run(["-i", str(video), *numbering, str(out_dir / "%d.jpg")])


def to_constant_rate(video: Path, out: Path, fps: int = 30) -> None:
    """Re-encode at a constant frame rate and high quality, without sound."""
    codec = ["-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p"]
    _run(["-i", str(video), "-an", "-vf", f"fps={fps}", *codec, str(out)])


def _h264() -> list[str]:
    """The hardware encoder on a Mac, libx264 elsewhere."""
    if sys.platform == "darwin":
        return ["-c:v", "h264_videotoolbox", "-q:v", "60"]
    return ["-c:v", "libx264", "-crf", "23"]


#: yuv420p needs even dimensions.
_PLAYABLE = ["-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]


def cut(video: Path, out: Path, start_s: float, end_s: float) -> None:
    """Save part of a video, with its sound if it has any. Re-encoded, so it starts on the exact frame."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.stem}.part{out.suffix}")  # an interrupted cut never looks finished
    part = ["-ss", f"{start_s:.3f}", "-i", str(video), "-t", f"{end_s - start_s:.3f}"]
    streams = ["-map", "0:v:0", "-map", "0:a:0?", "-c:a", "aac", "-b:a", "128k"]
    _run([*part, *streams, *_h264(), *_PLAYABLE, str(tmp)])
    tmp.replace(out)


class H264Writer:
    """Pipe BGR frames straight into ffmpeg; uses the hardware encoder on a Mac."""

    def __init__(self, path: Path, width: int, height: int, fps: float):
        source = ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-"]
        self._process = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", *source, *_h264(), *_PLAYABLE, str(path)],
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
