"""What every detector must provide."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from scout_amador.core.errors import ScoutError


@dataclass(frozen=True)
class Detections:
    """Boxes of one image, in that image's pixels."""

    xyxy: np.ndarray  # (n, 4)
    score: np.ndarray  # (n,)
    is_person: np.ndarray  # (n,) bool
    is_ball: np.ndarray  # (n,) bool


class Unsupported(ScoutError):
    """This machine can't run the detector in the way asked for. The message says why."""


class Detector(Protocol):
    def __call__(self, rgb: np.ndarray) -> Detections: ...

    def batch(self, images: list[np.ndarray], half: bool = False) -> list[Detections]:
        """One result per image, in order. Only `scout speed` uses it. Raises Unsupported."""
        ...

    def tensorrt(self, batch: int, height: int, width: int) -> Callable[[list[np.ndarray]], list[Detections]]:
        """Build a TensorRT engine for exactly `batch` images of this size. Raises Unsupported."""
        ...

    def describe(self) -> dict[str, str]:
        """Identity for the manifest: model, library version, weights hash, device."""
        ...


class CropTop:
    """Run a detector without the top of the frame, and give boxes in full-frame pixels."""

    def __init__(self, detector: Detector, share: float):
        self.detector, self.share = detector, share

    def __call__(self, rgb: np.ndarray) -> Detections:
        return self._shift(self.detector(self._crop(rgb)), rgb)

    def batch(self, images: list[np.ndarray], half: bool = False) -> list[Detections]:
        return self._each(images, lambda cropped: self.detector.batch(cropped, half))

    def tensorrt(self, batch: int, height: int, width: int) -> Callable[[list[np.ndarray]], list[Detections]]:
        run = self.detector.tensorrt(batch, height - self._top(height), width)
        return lambda images: self._each(images, run)

    def _top(self, height: int) -> int:
        return int(height * self.share)

    def _crop(self, rgb: np.ndarray) -> np.ndarray:
        return np.ascontiguousarray(rgb[self._top(rgb.shape[0]) :])

    def _shift(self, d: Detections, rgb: np.ndarray) -> Detections:
        top = self._top(rgb.shape[0])
        return Detections(d.xyxy + np.array([0, top, 0, top]), d.score, d.is_person, d.is_ball)

    def _each(
        self, images: list[np.ndarray], run: Callable[[list[np.ndarray]], list[Detections]]
    ) -> list[Detections]:
        found = run([self._crop(rgb) for rgb in images])
        return [self._shift(d, rgb) for d, rgb in zip(found, images, strict=True)]

    def describe(self) -> dict[str, str]:
        return {**self.detector.describe(), "crop_top": str(self.share)}
