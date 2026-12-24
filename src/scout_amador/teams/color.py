"""Team by vest colour, in two halves: a torso histogram (needs pixels) and a vote (doesn't)."""

from collections.abc import Iterable

import cv2
import numpy as np

from scout_amador.core.config import Hsv, TeamsConfig

# Hue in steps of 5. Saturation and value edges sit on the limits used by the colour ranges,
# so a vote from the histogram agrees with one from the pixels.
H_EDGES = np.arange(0, 181, 5)
S_EDGES = np.array([0, 40, 60, 80, 90, 120, 256])
V_EDGES = np.array([0, 30, 50, 60, 80, 180, 256])
SHAPE = (len(H_EDGES) - 1, len(S_EDGES) - 1, len(V_EDGES) - 1)
BINS = int(np.prod(SHAPE))

_S_INDEX = (np.digitize(np.arange(256), S_EDGES) - 1).astype(np.int32)
_V_INDEX = (np.digitize(np.arange(256), V_EDGES) - 1).astype(np.int32)
_H_INDEX = np.minimum(np.arange(256) // 5, SHAPE[0] - 1).astype(np.int32)


def torso_histogram(bgr: np.ndarray, box: np.ndarray) -> bytes:
    """Packed HSV histogram of the middle of the chest; empty when the player is too small."""
    x1, y1, x2, y2 = (float(v) for v in box)
    w, h = x2 - x1, y2 - y1
    left, right = int(x1 + 0.25 * w), int(x2 - 0.25 * w)
    top, bottom = int(y1 + 0.15 * h), int(y1 + 0.50 * h)
    crop = bgr[max(top, 0) : max(bottom, 0), max(left, 0) : max(right, 0)]
    if crop.size == 0 or crop.shape[0] < 3 or crop.shape[1] < 2:
        return b""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    flat = (_H_INDEX[hsv[:, 0]] * SHAPE[1] + _S_INDEX[hsv[:, 1]]) * SHAPE[2] + _V_INDEX[hsv[:, 2]]
    return pack(np.bincount(flat, minlength=BINS))


def pack(counts: np.ndarray) -> bytes:
    """Non-empty bins as little-endian uint16 pairs: bin, count."""
    used = np.flatnonzero(counts)
    pairs = np.column_stack([used, np.minimum(counts[used], 65535)])
    return pairs.astype("<u2").tobytes()


def unpack(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    pairs = np.frombuffer(data, "<u2").reshape(-1, 2).astype(np.int64)
    return pairs[:, 0], pairs[:, 1]


def mean_colour(torsos: Iterable[bytes | None]) -> np.ndarray | None:
    """The mean of a tracklet's packed histograms, each frame counting the same. It adds up to 1.

    None if every frame is empty.
    """
    total, frames = np.zeros(BINS), 0
    for torso in torsos:
        if not torso:
            continue
        bins, counts = unpack(torso)
        total[bins] += counts / counts.sum()
        frames += 1
    return total / frames if frames else None


def _mask(ranges: list[tuple[Hsv, Hsv]]) -> np.ndarray:
    """Bins whose centre lies in any of the ranges."""
    h, s, v = ((e[:-1] + e[1:] - 1) / 2 for e in (H_EDGES, S_EDGES, V_EDGES))
    hh, ss, vv = np.meshgrid(h, s, v, indexing="ij")
    mask = np.zeros(SHAPE, bool)
    for lo, hi in ranges:
        mask |= (hh >= lo[0]) & (hh <= hi[0]) & (ss >= lo[1]) & (ss <= hi[1]) & (vv >= lo[2]) & (vv <= hi[2])
    return mask.ravel()


class TeamVoter:
    def __init__(self, c: TeamsConfig):
        self.config = c
        self._masks = np.stack([_mask(c.colors[t]) for t in c.names])

    def vote(self, torso: bytes) -> str | None:
        """The vest colour of one player in one frame, or None when it isn't clear."""
        if not torso:
            return None
        bins, counts = unpack(torso)
        share = (self._masks[:, bins] * counts).sum(axis=1) / counts.sum()
        order = np.argsort(-share, kind="stable")
        best = share[order[0]]
        second = share[order[1]] if len(order) > 1 else 0.0
        clear = best >= self.config.min_share and best >= self.config.min_ratio * second
        return self.config.names[order[0]] if clear else None

    def decide(self, votes: dict[str, int], frames: int) -> str | None:
        """The team of a tracklet from its votes, or None when they are too few."""
        if not votes:
            return None
        team = max(self.config.names, key=lambda t: votes.get(t, 0))
        need = max(self.config.min_votes, self.config.min_vote_share * frames)
        return team if votes.get(team, 0) >= need else None
