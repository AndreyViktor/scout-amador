"""WASB finds the ball in 3 frames at a time, on overlapping windows. For `scout bench` only (ADR-028)."""

import hashlib
from importlib.metadata import version
from pathlib import Path

import cv2
import numpy as np
import torch

from scout_amador.core.errors import ScoutError

from .rfdetr import pick_device
from .wasb_net import WasbNet

#: What the network takes, in pixels.
INPUT_WIDTH, INPUT_HEIGHT = 512, 288
#: The mean and spread of ImageNet's colours, with which WASB was trained.
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
#: Neighbouring windows share at least a fifth of their side.
STEP = 0.8
#: Heat above this is a candidate. The authors use 0.5, where almost nothing is found on our footage.
MIN_HEAT = 0.1
#: Candidates of two windows closer than this are one ball, in pixels at 1080p. Half of what counts as a hit.
SAME_PX = 10
#: Windows given to the network at once, so that many narrow ones still fit in memory.
BATCH = 8


def _starts(length: int, size: int) -> list[int]:
    if length <= size:
        return [0]
    steps = -(-(length - size) // int(size * STEP))
    return [i * (length - size) // steps for i in range(steps + 1)]


def windows(width: int, height: int, window: int, top: int = 0) -> list[tuple[int, int]]:
    """(x, y) of the top left corner of each window. Together they cover the frame from `top` down.

    A window is `window` pixels wide, in the shape of the network's input. One that is larger than what it
    has to cover goes past the right or the bottom of the frame.
    """
    tall = round(window * INPUT_HEIGHT / INPUT_WIDTH)
    return [(x, top + y) for y in _starts(height - top, tall) for x in _starts(width, window)]


def _load(path: Path) -> WasbNet:
    try:
        saved = torch.load(path, map_location="cpu", weights_only=True)  # never runs code from the file
    except OSError as e:
        raise ScoutError(f"can't open the weights {path}: {e}") from e
    except Exception as e:  # torch, pickle and zipfile each raise their own for a file that isn't theirs
        raise ScoutError(f"can't open the weights {path}: not a file of PyTorch weights") from e
    net = WasbNet()
    try:
        # Weights saved from several GPUs have `module.` before each name.
        named = {name.removeprefix("module."): w for name, w in saved["model_state_dict"].items()}
        net.load_state_dict(named, strict=True)
    except (AttributeError, KeyError, RuntimeError, TypeError) as e:
        raise ScoutError(f"the weights {path} are not WASB's: their parts have other names or sizes") from e
    return net.eval()


def network_input(images: list[np.ndarray], x: int, y: int, window: int) -> np.ndarray:
    """One window of 3 RGB images, `window` pixels wide, as the network takes it: (9, height, width).

    Black where it goes past the frame. The training uses it too, so both see images the same way.
    """
    k = INPUT_WIDTH / window
    move = np.array([[k, 0, -x * k], [0, k, -y * k]], np.float32)
    size = (INPUT_WIDTH, INPUT_HEIGHT)
    small = [cv2.warpAffine(rgb, move, size, flags=cv2.INTER_LINEAR) for rgb in images]
    colours = [(s.astype(np.float32) / 255 - MEAN) / STD for s in small]
    return np.concatenate(colours, axis=2).transpose(2, 0, 1)


class Wasb:
    """Called with 3 consecutive RGB images, gives an (n, 3) array of x, y, score for each, strongest first.

    Positions are in full-frame pixels. The score is the highest heat of the candidate, from 0 to 1.
    """

    def __init__(self, window: int, weights: Path, device: str = "auto", crop_top: float = 0.0):
        self._window, self._weights, self._crop_top = window, weights, crop_top
        self._device = pick_device(device)
        self._net = _load(weights).to(self._device)

    def __call__(self, images: list[np.ndarray]) -> list[np.ndarray]:
        height, width = images[0].shape[:2]
        corners = windows(width, height, self._window, int(height * self._crop_top))
        found = [[] for _ in images]  # for each image: x, y, score, window
        for i in range(0, len(corners), BATCH):
            for w, heats in enumerate(self._heat(images, corners[i : i + BATCH]), start=i):
                for of_image, heat in zip(found, heats, strict=True):
                    of_image.extend((*c, w) for c in self._candidates(heat, *corners[w]))
        return [_without_copies(c, width, height) for c in found]

    def _heat(self, images: list[np.ndarray], corners: list[tuple[int, int]]) -> np.ndarray:
        """(windows, images, height, width) of the network's input, from 0 to 1."""
        x = np.stack([network_input(images, *at, self._window) for at in corners])
        with torch.inference_mode():
            heat = self._net(torch.from_numpy(x).to(self._device))
            return heat.sigmoid().float().cpu().numpy()

    def _candidates(self, heat: np.ndarray, x: int, y: int) -> list[tuple[float, float, float]]:
        """Each group of touching pixels with heat, at its centre weighted by the heat."""
        count, groups = cv2.connectedComponents((heat > MIN_HEAT).astype(np.uint8))
        k = self._window / INPUT_WIDTH
        found = []
        for group in range(1, count):  # 0 is the background
            ys, xs = np.nonzero(groups == group)
            h = heat[ys, xs]
            at = x + k * np.average(xs, weights=h), y + k * np.average(ys, weights=h)
            found.append((float(at[0]), float(at[1]), float(h.max())))
        return found

    def describe(self) -> dict[str, str]:
        with open(self._weights, "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        return {
            "model": "wasb",
            "window": str(self._window),
            "crop_top": str(self._crop_top),
            "torch": version("torch"),
            "weights": self._weights.name,
            "weights_sha256": digest,
            "device": self._device,
        }


def _without_copies(found: list[tuple[float, float, float, int]], width: int, height: int) -> np.ndarray:
    """What two windows saw of one ball comes back once, with the stronger heat. Strongest first."""
    near = SAME_PX * height / 1080
    kept: list[tuple[float, float, float, int]] = []
    for x, y, score, window in sorted(found, key=lambda c: -c[2]):
        if x >= width or y >= height:  # in the black part of a window
            continue
        if not any(w != window and np.hypot(x - a, y - b) < near for a, b, _, w in kept):
            kept.append((x, y, score, window))
    return np.array([c[:3] for c in kept], float).reshape(-1, 3)
