"""Small moving blobs as ball candidates. Works because the camera is fixed."""

import cv2
import numpy as np

from scout_amador.core.config import MotionConfig


def to_gray(bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)


def motion_candidates(before: np.ndarray, now: np.ndarray, after: np.ndarray, c: MotionConfig) -> np.ndarray:
    """(n, 3) array of x, y, score, strongest first.

    A pixel moved if it differs from both the earlier and the later frame, which keeps the blob
    at its current place only. The score is the blob's mean difference, from 0 to 1.
    """
    scale = now.shape[0] / 1080
    diff = cv2.GaussianBlur(cv2.min(cv2.absdiff(now, before), cv2.absdiff(now, after)), (3, 3), 0)
    mask = (diff > c.threshold).astype(np.uint8)
    n, labels, stats, centres = cv2.connectedComponentsWithStats(mask)
    width, height, area = stats[:, 2], stats[:, 3], stats[:, 4]
    small = (area >= c.min_area * scale**2) & (area <= c.max_area * scale**2)
    shape = (np.maximum(width, height) <= c.max_side * scale) & (
        np.minimum(width, height) >= c.min_side * scale
    )
    keep = small & shape
    keep[0] = False  # background
    if not keep.any():
        return np.empty((0, 3))
    total = np.bincount(labels.ravel(), weights=diff.ravel(), minlength=n)
    score = total[keep] / area[keep] / 255
    order = np.argsort(-score, kind="stable")[: c.max_per_frame]
    return np.column_stack([centres[keep], score])[order]
