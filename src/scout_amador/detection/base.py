"""What every detector must provide."""

from dataclasses import dataclass
from typing import Protocol

import numpy as np


@dataclass(frozen=True)
class Detections:
    """Boxes of one image, in that image's pixels."""

    xyxy: np.ndarray  # (n, 4)
    score: np.ndarray  # (n,)
    is_person: np.ndarray  # (n,) bool
    is_ball: np.ndarray  # (n,) bool


class Detector(Protocol):
    def __call__(self, rgb: np.ndarray) -> Detections: ...

    def describe(self) -> dict[str, str]:
        """Identity for the manifest: model, library version, weights hash, device."""
        ...


class CropTop:
    """Run a detector without the top of the frame, and give boxes in full-frame pixels."""

    def __init__(self, detector: Detector, share: float):
        self.detector, self.share = detector, share

    def __call__(self, rgb: np.ndarray) -> Detections:
        top = int(rgb.shape[0] * self.share)
        d = self.detector(np.ascontiguousarray(rgb[top:]))
        return Detections(d.xyxy + np.array([0, top, 0, top]), d.score, d.is_person, d.is_ball)

    def describe(self) -> dict[str, str]:
        return {**self.detector.describe(), "crop_top": str(self.share)}
