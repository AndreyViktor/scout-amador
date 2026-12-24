"""Cut a part of a game and add it to the data folder as a clip for labelling."""

import math
import tempfile
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import CutFrom, Workspace
from scout_amador.video.encode import STEADY_FPS, cut_steady, frame_at

from .register import register


def cut_clip(root: Path, game_id: str, at_s: float, seconds: float) -> Workspace:
    """Add the clip <game>-<number of its first frame>, which starts on the first frame at or after at_s."""
    game = Workspace.open(root, game_id)
    if not (math.isfinite(at_s) and at_s >= 0):
        raise ScoutError(f"bad start {at_s}: give the second of the game, 0 or more")
    count = round(seconds * STEADY_FPS) if math.isfinite(seconds) else 0
    if count < 1:
        raise ScoutError(f"bad length {seconds}: give at least one frame, 1/{STEADY_FPS} of a second")
    fps = game.info.fps
    first = frame_at(at_s, fps)
    clip_id = f"{game_id}-{first:06d}"
    if clip_id in Workspace.ids(root):
        raise ScoutError(f"clip {clip_id!r} already exists")
    with tempfile.TemporaryDirectory() as folder:
        video = Path(folder) / "clip.mp4"
        cut_steady(game.videos(), video, first, count)
        origin = CutFrom(game=game_id, start_s=first / fps)
        return register(root, clip_id, video, "clip", copy=True, cut_from=origin)
