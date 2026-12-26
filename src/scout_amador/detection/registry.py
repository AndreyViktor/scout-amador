"""Turn a model spec such as "rfdetr-small@1280" or "rfdetr-small@1280+5tiles" into a detector.

WASB has names too, such as "wasb@900:<weights>", but only `scout bench` runs it.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from scout_amador.core.errors import ScoutError

from .base import CropTop, Detector
from .tiles import Tiles

_SPEC = re.compile(
    r"rfdetr-(?P<size>nano|small|medium|base|large)(@(?P<side>\d+))?(\+(?P<tiles>\d+)tiles)?(:(?P<weights>.+))?"
)
#: From 10 tiles on, a tile would overlap more than its neighbours.
MAX_TILES = 9
_WASB = re.compile(r"wasb(@(?P<window>\d+))?:(?P<weights>.+)")
WASB_FORM = "wasb[@<window width>]:<weights>"
#: The width the network takes, so each window is seen at the frame's own scale.
WASB_WINDOW = 512
#: Narrower windows only enlarge the picture, and there would be thousands of them.
MIN_WASB_WINDOW = 128


@dataclass(frozen=True)
class ModelSpec:
    size: str
    long_side: int | None  # of each tile, if there are tiles
    tiles: int | None
    weights: Path | None


def parse_spec(spec: str) -> ModelSpec:
    m = _SPEC.fullmatch(spec)
    if not m:
        form = "rfdetr-<nano|small|medium|base|large>[@<long side>][+<2 to 9>tiles][:<weights>]"
        raise ScoutError(f"unknown model {spec!r}; expected {form}, or {WASB_FORM} in `scout bench`")
    side = int(m["side"]) if m["side"] else None
    if side is not None and side < 32:
        raise ScoutError(f"model input size must be at least 32, got {side}")
    tiles = int(m["tiles"]) if m["tiles"] else None
    if tiles is not None and not 2 <= tiles <= MAX_TILES:
        raise ScoutError(f"the number of tiles must be from 2 to {MAX_TILES}, got {tiles}")
    weights = Path(m["weights"]) if m["weights"] else None
    if weights and not weights.exists():
        raise ScoutError(f"no such weights file: {weights}")
    return ModelSpec(m["size"], side, tiles, weights)


def parse_wasb(spec: str) -> tuple[int, Path] | None:
    """The width of the windows and the weights file, or None if the name is of another model."""
    if not re.match(r"wasb\b", spec):
        return None
    m = _WASB.fullmatch(spec)
    if not m:
        raise ScoutError(f"can't read the model {spec!r}; expected {WASB_FORM}")
    window = int(m["window"]) if m["window"] else WASB_WINDOW
    if window < MIN_WASB_WINDOW:
        raise ScoutError(f"WASB's windows must be at least {MIN_WASB_WINDOW} pixels wide, got {window}")
    weights = Path(m["weights"])
    if not weights.is_file():
        raise ScoutError(f"no such weights file: {weights}; expected {WASB_FORM}")
    return window, weights


def make_detector(spec: str, device: str = "auto", crop_top: float = 0.0) -> Detector:
    if parse_wasb(spec):
        raise ScoutError(f"WASB runs only in `scout bench`, not here: {spec!r}")
    s = parse_spec(spec)
    from .rfdetr import RfdetrDetector  # loads torch

    detector: Detector = RfdetrDetector(s.size, s.long_side, s.weights, device)
    if s.tiles:
        detector = Tiles(detector, s.tiles)
    return CropTop(detector, crop_top) if crop_top else detector
