"""Polygon tests in pixel coordinates."""

from collections.abc import Sequence

import cv2
import numpy as np


def inside(
    polygon: Sequence[tuple[float, float]] | None, points: np.ndarray, margin: float = 0.0
) -> np.ndarray:
    """Which (x, y) points lie in the polygon, or within margin pixels of it. No polygon means all do."""
    points = np.asarray(points, float).reshape(-1, 2)
    if polygon is None:
        return np.ones(len(points), bool)
    contour = np.asarray(polygon, np.float32).reshape(-1, 1, 2)
    distance = [cv2.pointPolygonTest(contour, (float(x), float(y)), True) for x, y in points]
    return np.asarray(distance, float).reshape(-1) >= -margin
