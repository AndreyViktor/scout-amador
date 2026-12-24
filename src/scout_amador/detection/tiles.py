"""Run a detector on overlapping tiles side by side, instead of on the whole width at once."""

from collections.abc import Callable

import numpy as np

from .base import Detections, Detector

#: What two neighbouring tiles share, as a part of the image's width. Changing it, or a value below,
#: changes what the detect stage saves: raise that stage's version.
OVERLAP = 0.1
#: Two boxes of one class from two tiles are the same thing from this intersection over union up.
SAME_IOU = 0.3
#: A cut box is also a copy when a better one covers this much of it.
COVERED = 0.5
#: A box that ends this close to an inner edge of its tile, in pixels, is cut by it.
EDGE_PX = 2


def tile_spans(width: int, count: int) -> list[tuple[int, int]]:
    """(start, end) of each tile. All are equally wide, and together they cover the width."""
    size = round(width * (1 + OVERLAP * (count - 1)) / count)
    starts = [round(i * (width - size) / (count - 1)) for i in range(count)]
    return [(start, start + size) for start in starts]


class Tiles:
    """Cut each image into `count` tiles of its full height, and give boxes in the image's pixels.

    What two tiles saw of the same thing comes back once. Boxes are left out, never changed.
    """

    def __init__(self, detector: Detector, count: int):
        self.detector, self.count = detector, count

    def __call__(self, rgb: np.ndarray) -> Detections:
        return self._join([self.detector(tile) for tile in self._cut(rgb)], rgb.shape[1])

    def batch(self, images: list[np.ndarray], half: bool = False) -> list[Detections]:
        return self._each(images, lambda tiles: self.detector.batch(tiles, half))

    def tensorrt(self, batch: int, height: int, width: int) -> Callable[[list[np.ndarray]], list[Detections]]:
        start, end = tile_spans(width, self.count)[0]
        run = self.detector.tensorrt(batch * self.count, height, end - start)
        return lambda images: self._each(images, run)

    def describe(self) -> dict[str, str]:
        return {**self.detector.describe(), "tiles": str(self.count), "tile_overlap": str(OVERLAP)}

    def _cut(self, rgb: np.ndarray) -> list[np.ndarray]:
        return [np.ascontiguousarray(rgb[:, a:b]) for a, b in tile_spans(rgb.shape[1], self.count)]

    def _each(
        self, images: list[np.ndarray], run: Callable[[list[np.ndarray]], list[Detections]]
    ) -> list[Detections]:
        found = run([tile for rgb in images for tile in self._cut(rgb)])
        n = self.count
        return [self._join(found[i * n : (i + 1) * n], rgb.shape[1]) for i, rgb in enumerate(images)]

    def _join(self, found: list[Detections], width: int) -> Detections:
        spans = tile_spans(width, self.count)
        xyxy = np.concatenate(
            [d.xyxy + np.array([a, 0, a, 0]) for d, (a, _) in zip(found, spans, strict=True)]
        )
        score, is_person, is_ball = (
            np.concatenate([getattr(d, name) for d in found]) for name in ("score", "is_person", "is_ball")
        )
        tile = np.repeat(np.arange(self.count), [len(d.score) for d in found])
        keep = ~_copies(xyxy, score, 2 * is_person + is_ball, tile, spans)
        return Detections(xyxy[keep], score[keep], is_person[keep], is_ball[keep])


def _copies(
    xyxy: np.ndarray, score: np.ndarray, kind: np.ndarray, tile: np.ndarray, spans: list[tuple[int, int]]
) -> np.ndarray:
    """Which boxes repeat a better one of the same kind from another tile.

    A whole box is better than a cut one, whatever their scores. Then the higher score is.
    """
    start, end = np.array(spans)[tile].T
    left, right = tile > 0, tile < len(spans) - 1  # the sides where the tile has a neighbour
    x1, x2 = xyxy[:, 0], xyxy[:, 2]
    cut = (left & (x1 <= start + EDGE_PX)) | (right & (x2 >= end - EDGE_PX))
    # Only a box that reaches into an overlap can have a copy.
    before_ends = np.array([0, *(b for _, b in spans[:-1])])[tile]
    after_starts = np.array([*(a for a, _ in spans[1:]), 0])[tile]
    shared = np.flatnonzero((left & (x1 < before_ends)) | (right & (x2 > after_starts)))

    order = shared[np.lexsort((-score[shared], cut[shared]))]
    box, kind, tile, cut = xyxy[order], kind[order], tile[order], cut[order]
    size = np.maximum(
        np.minimum(box[:, None, 2:], box[None, :, 2:]) - np.maximum(box[:, None, :2], box[None, :, :2]), 0
    )
    both = size.prod(axis=2)
    area = (box[:, 2:] - box[:, :2]).prod(axis=1)
    # same[i, j]: box j is a copy of box i, if i is the better one.
    same = (both >= SAME_IOU * (area[:, None] + area - both)) | (cut & (both >= COVERED * area))
    same &= (both > 0) & (kind[:, None] == kind) & (tile[:, None] != tile)
    gone = np.zeros(len(order), bool)
    for i in range(len(order)):
        if not gone[i]:
            gone[i + 1 :] |= same[i, i + 1 :]
    copies = np.zeros(len(score), bool)
    copies[order[gone]] = True
    return copies
