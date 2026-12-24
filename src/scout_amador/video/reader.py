"""Read a range of frames from constant-frame-rate video, in one file or several."""

from collections.abc import Generator, Iterator, Sequence
from pathlib import Path

import cv2
import numpy as np

from scout_amador.core.errors import ScoutError

#: One file, or a game's files in playing order, each with its recorded number of frames.
Video = Path | Sequence[tuple[Path, int]]


def read_frames(
    video: Video, start: int = 0, stop: int | None = None, every: int = 1
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (frame number, BGR image) for the frames from start to stop - 1 that `every` divides.

    Several files are one timeline: numbers carry on from one file to the next. A file in a list that
    ends before its recorded number of frames is an error, because every later number would be wrong.
    """
    if isinstance(video, Path):
        yield from _read_file(video, 0, start, stop, every)
        return
    offset = 0
    for path, frames in video:
        end = offset + frames
        first, last = max(start, offset), end if stop is None else min(stop, end)
        if first < last:
            reached = yield from _read_file(path, offset, first, last, every)
            if reached < last:
                raise ScoutError(
                    f"cannot read frame {reached - offset} of {path}, "
                    f"which had {frames} frames when the game was added"
                )
        offset = end


def _read_file(
    path: Path, offset: int, start: int, stop: int | None, every: int
) -> Generator[tuple[int, np.ndarray], None, int]:
    """Read one file whose first frame has the number `offset`. Returns the first number not read."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ScoutError(f"cannot open video {path}")
        if start > offset:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start - offset)
        i = start
        while stop is None or i < stop:
            if i % every:  # skipped frames are still decoded, but not converted to an image
                if not cap.grab():
                    break
            else:
                ok, image = cap.read()
                if not ok:
                    break
                yield i, image
            i += 1
        return i
    finally:
        cap.release()
