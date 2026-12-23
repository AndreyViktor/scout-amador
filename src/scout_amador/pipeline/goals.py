"""Prepare a game for the goal marking page, and save what was drawn."""

import cv2
import yaml

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.review.goal_marker.server import Goals, GoalSession
from scout_amador.storage.workspace import Workspace
from scout_amador.video.reader import read_frames


def save_goals(ws: Workspace, goals: Goals) -> None:
    text = "# Written by `scout mark-goals`.\n" + yaml.safe_dump({"attacks": {"goals": goals}})
    tmp = ws.goals_path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(ws.goals_path)


def open_goals(ws: Workspace, config: EngineConfig, at_s: float) -> GoalSession:
    info = ws.info
    n = round(at_s * info.fps)
    if not 0 <= n < info.frames:
        raise ScoutError(f"--at must be between 0 and {info.frames / info.fps:.0f} seconds")
    still = next(read_frames(ws.video(), n, n + 1), None)
    if still is None:
        raise ScoutError(f"cannot read frame {n} of {ws.id!r}")
    jpeg = cv2.imencode(".jpg", still[1], [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
    marked = {goal: [list(p) for p in polygon] for goal, polygon in config.attacks.goals.items()}
    return GoalSession(ws.id, jpeg, info.width, info.height, marked, lambda goals: save_goals(ws, goals))
