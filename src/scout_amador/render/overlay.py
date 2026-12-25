"""Draw stored results on a frame. Nothing is detected here."""

from collections.abc import Collection
from itertools import pairwise

import cv2
import numpy as np

COLOURS = {  # BGR
    "red": (40, 40, 235),
    "orange": (0, 140, 255),
    "yellow": (0, 230, 255),
    "green": (0, 200, 0),
    "blue": (235, 110, 20),
    "white": (255, 255, 255),
    "black": (30, 30, 30),
}
UNKNOWN_COLOUR = (170, 170, 170)
BALL_COLOUR = (0, 255, 255)
_FONT = cv2.FONT_HERSHEY_SIMPLEX


def draw(
    image: np.ndarray,
    time_s: float,
    players: list[dict],
    trail: list[tuple[float, float]],
    ball: dict | None,
    possessor: int | None,
    polygon: list[tuple[float, float]] | None = None,
    marked: Collection[int] | None = None,
) -> None:
    """Draw on the image in place. Players need x1..y2, tracklet_id, player_id and team.

    With `marked`, only those tracklets have a thick box and a label.
    """
    if polygon is not None:
        cv2.polylines(image, [np.array(polygon, np.int32).reshape(-1, 1, 2)], True, BALL_COLOUR, 1)
    for p in players:
        tid, colour = p["tracklet_id"], COLOURS.get(p["team"], UNKNOWN_COLOUR)
        x1, y1, x2, y2 = (int(p[k]) for k in ("x1", "y1", "x2", "y2"))
        if marked is not None and tid not in marked:
            cv2.rectangle(image, (x1, y1), (x2, y2), colour, 1)
            continue
        thick = marked is not None or tid == possessor
        cv2.rectangle(image, (x1, y1), (x2, y2), colour, 3 if thick else 2)
        label = f"#{tid} P{p['player_id']}" + (" *" if tid == possessor else "")
        at = (x1, max(y1 - 6, 12))
        cv2.putText(image, label, at, _FONT, 0.55, (0, 0, 0), 4)
        cv2.putText(image, label, at, _FONT, 0.55, colour, 2)
    points = [(int(x), int(y)) for x, y in trail]
    for a, b in pairwise(points):
        cv2.line(image, a, b, BALL_COLOUR, 2)
    if ball:
        x, y = int(ball["x"]), int(ball["y"])
        cv2.circle(image, (x, y), 10, BALL_COLOUR, 2)
        # A filled position has no score: nobody saw the ball there.
        note = "inferred" if ball["score"] is None else f"{ball['score']:.2f}"
        cv2.putText(image, f"ball {note}", (x + 12, y - 8), _FONT, 0.45, BALL_COLOUR, 1)
    found = "NO" if not ball else "inferred" if ball["score"] is None else "yes"
    has = f"#{possessor}" if possessor is not None else "-"
    hud = f"t={time_s:6.2f}s  players={len(players)}  ball={found}  possession={has}"
    cv2.rectangle(image, (0, 0), (image.shape[1], 30), (0, 0, 0), -1)
    cv2.putText(image, hud, (10, 21), _FONT, 0.6, (255, 255, 255), 1)
