"""RF-DETR adapter (Apache-2.0, ADR-006)."""

import hashlib
import platform
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path

import numpy as np
import torch

from .base import Detections, Unsupported

COCO_PERSON, COCO_BALL = 1, 37
#: Below any score we save, so the caller decides what to keep.
FLOOR = 0.01
#: What rfdetr needs to build a half-precision TensorRT engine and run it.
TENSORRT_PACKAGES = ("tensorrt", "polygraphy", "onnx", "onnxconverter_common")
STOCK_CACHE = Path.home() / ".cache" / "roboflow" / "models"


def pick_device(name: str) -> str:
    if name != "auto":
        return name
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def device_name(name: str) -> str:
    """The device with its hardware, such as "cuda (Tesla L4)" or "mps (arm64)"."""
    device = pick_device(name)
    return f"{device} ({torch.cuda.get_device_name() if device == 'cuda' else platform.machine()})"


@contextmanager
def _memory_checked() -> Iterator[None]:
    """Running out of memory is something this machine can't do. Any other error passes."""
    try:
        yield
    except RuntimeError as e:  # torch.OutOfMemoryError is one; the Mac's GPU may raise a plain one
        if isinstance(e, torch.OutOfMemoryError) or "out of memory" in str(e).lower():
            raise Unsupported("not enough memory") from e
        raise


def _detections(d) -> Detections:
    return Detections(d.xyxy, d.confidence, d.class_id == COCO_PERSON, d.class_id == COCO_BALL)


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
        shape = self._shape(*rgb.shape[:2])
        return _detections(self._model.predict(rgb, threshold=FLOOR, include_source_image=False, **shape))

    def _shape(self, height: int, width: int) -> dict[str, tuple[int, int]]:
        return {"shape": input_shape(width, height, self._long_side)} if self._long_side else {}

    def batch(self, images: list[np.ndarray], half: bool = False) -> list[Detections]:
        """The images must have the same size."""
        if half and self._device == "cpu":
            raise Unsupported("half precision needs a GPU: on the CPU it is much slower than full")
        shape = self._shape(*images[0].shape[:2])
        with _memory_checked(), torch.autocast(self._device, dtype=torch.float16, enabled=half):
            found = self._model.predict(images, threshold=FLOOR, include_source_image=False, **shape)
        return [_detections(d) for d in found]

    def tensorrt(self, batch: int, height: int, width: int) -> Callable[[list[np.ndarray]], list[Detections]]:
        if self._device != "cuda":
            raise Unsupported("TensorRT needs an NVIDIA GPU")
        missing = [name for name in TENSORRT_PACKAGES if find_spec(name) is None]
        if missing:
            install = f'uv pip install "rfdetr[tensorrt]=={version("rfdetr")}"'
            raise Unsupported(f"TensorRT needs missing packages ({', '.join(missing)}): {install}")
        import rfdetr

        with tempfile.TemporaryDirectory() as folder, _memory_checked():
            path = self._model.export(
                output_dir=folder,
                format="tensorrt",
                fp16=True,
                batch_size=batch,
                verbose=False,
                **self._shape(height, width),
            )
            engine = rfdetr.RFDETRInference(path)  # reads the whole file

        def run(images: list[np.ndarray]) -> list[Detections]:
            with _memory_checked():
                found = engine.predict(images, threshold=FLOOR, include_source_image=False)
            return [_detections(d) for d in found]

        return run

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
