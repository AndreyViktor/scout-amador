"""Read a range of frames from a constant-frame-rate video."""

from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from scout_amador.core.errors import ScoutError


def read_frames(
    path: Path, start: int = 0, stop: int | None = None, every: int = 1
) -> Iterator[tuple[int, np.ndarray]]:
    """Yield (frame number, BGR image) for the frames from start to stop - 1 that `every` divides."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ScoutError(f"cannot open video {path}")
        if start:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        i = start
        while stop is None or i < stop:
            if i % every:  # skipped frames are still decoded, but not converted to an image
                if not cap.grab():
                    return
            else:
                ok, image = cap.read()
                if not ok:
                    return
                yield i, image
            i += 1
    finally:
        cap.release()
