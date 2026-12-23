"""Turn a model spec such as "rfdetr-small@1280" into a detector."""

import re
from dataclasses import dataclass
from pathlib import Path

from scout_amador.core.errors import ScoutError

from .base import CropTop, Detector

_SPEC = re.compile(r"rfdetr-(?P<size>nano|small|medium|base|large)(@(?P<side>\d+))?(:(?P<weights>.+))?")


@dataclass(frozen=True)
class ModelSpec:
    size: str
    long_side: int | None
    weights: Path | None


def parse_spec(spec: str) -> ModelSpec:
    m = _SPEC.fullmatch(spec)
    if not m:
        form = "rfdetr-<nano|small|medium|base|large>[@<long side>][:<weights>]"
        raise ScoutError(f"unknown model {spec!r}; expected {form}")
    side = int(m["side"]) if m["side"] else None
    if side is not None and side < 32:
        raise ScoutError(f"model input size must be at least 32, got {side}")
    weights = Path(m["weights"]) if m["weights"] else None
    if weights and not weights.exists():
        raise ScoutError(f"no such weights file: {weights}")
    return ModelSpec(m["size"], side, weights)


def make_detector(spec: str, device: str = "auto", crop_top: float = 0.0) -> Detector:
    s = parse_spec(spec)
    from .rfdetr import RfdetrDetector  # loads torch

    detector = RfdetrDetector(s.size, s.long_side, s.weights, device)
    return CropTop(detector, crop_top) if crop_top else detector
