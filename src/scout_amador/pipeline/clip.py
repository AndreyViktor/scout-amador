"""Cut a part of a game and add it to the data folder as a clip for labelling."""

import math
import tempfile
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import CutFrom, Workspace
from scout_amador.video.encode import STEADY_FPS, cut_steady, frame_at

from .register import register


def clip_id(game_id: str, first: int) -> str:
    """The id of the clip that starts on this frame of the game."""
    return f"{game_id}-{first:06d}"


def clip_frames(seconds: float) -> int:
    """How many frames a clip of this length has."""
    return round(seconds * STEADY_FPS)


def cut_clip(root: Path, game_id: str, at_s: float, seconds: float) -> Workspace:
    """Add the clip <game>-<number of its first frame>, which starts on the first frame at or after at_s."""
    game = Workspace.open(root, game_id)
    if not (math.isfinite(at_s) and at_s >= 0):
        raise ScoutError(f"bad start {at_s}: give the second of the game, 0 or more")
    count = clip_frames(seconds) if math.isfinite(seconds) else 0
    if count < 1:
        raise ScoutError(f"bad length {seconds}: give at least one frame, 1/{STEADY_FPS} of a second")
    fps = game.info.fps
    first = frame_at(at_s, fps)
    name = clip_id(game_id, first)
    if name in Workspace.ids(root):
        raise ScoutError(f"clip {name!r} already exists")
    with tempfile.TemporaryDirectory() as folder:
        video = Path(folder) / "clip.mp4"
        cut_steady(game.videos(), video, first, count)
        origin = CutFrom(game=game_id, start_s=first / fps)
        return register(root, name, video, "clip", copy=True, cut_from=origin)
