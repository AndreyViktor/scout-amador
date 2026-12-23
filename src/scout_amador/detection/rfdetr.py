"""RF-DETR adapter (Apache-2.0, ADR-006)."""

import hashlib
from importlib.metadata import version
from pathlib import Path

import numpy as np
import torch

from .base import Detections

COCO_PERSON, COCO_BALL = 1, 37
#: Below any score we save, so the caller decides what to keep.
FLOOR = 0.01
STOCK_CACHE = Path.home() / ".cache" / "roboflow" / "models"


def pick_device(name: str) -> str:
    if name != "auto":
        return name
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def input_shape(width: int, height: int, long_side: int) -> tuple[int, int]:
    """(height, width) of the model input: long_side by the nearest matching multiple of 32."""
    long_side = long_side // 32 * 32
    short = max(1, round(long_side * min(width, height) / max(width, height) / 32)) * 32
    return (short, long_side) if width >= height else (long_side, short)


class RfdetrDetector:
    def __init__(self, size: str, long_side: int | None, weights: Path | None, device: str):
        import rfdetr  # slow import, only needed when detecting

        self._name, self._long_side, self._device = f"rfdetr-{size}", long_side, pick_device(device)
        kwargs = {"pretrain_weights": str(weights)} if weights else {}
        self._model = getattr(rfdetr, f"RFDETR{size.capitalize()}")(device=self._device, **kwargs)
        self._weights = weights or STOCK_CACHE / Path(str(self._model.model_config.pretrain_weights)).name

    def __call__(self, rgb: np.ndarray) -> Detections:
        h, w = rgb.shape[:2]
        kwargs = {"shape": input_shape(w, h, self._long_side)} if self._long_side else {}
        d = self._model.predict(rgb, threshold=FLOOR, include_source_image=False, **kwargs)
        return Detections(d.xyxy, d.confidence, d.class_id == COCO_PERSON, d.class_id == COCO_BALL)

    def describe(self) -> dict[str, str]:
        digest = "unknown"
        if self._weights.exists():
            with open(self._weights, "rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
        return {
            "model": self._name,
            "long_side": str(self._long_side or "default"),
            "rfdetr": version("rfdetr"),
            "torch": version("torch"),
            "weights": self._weights.name,
            "weights_sha256": digest,
            "device": self._device,
        }
