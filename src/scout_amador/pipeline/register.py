"""Add a video to the data folder as a game or a clip."""

import shutil
from pathlib import Path
from typing import Literal

from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace, fingerprint
from scout_amador.video.probe import probe


def register(
    root: Path, game_id: str, video: Path, kind: Literal["game", "clip"], copy: bool = False
) -> Workspace:
    ws = Workspace(root, game_id)
    info = probe(video)
    if not info.constant_rate:
        # Frame / fps would drift, and seeking to a chunk would land on the wrong frame.
        raise ScoutError(f"{video.name} has an uneven frame rate; re-encode it at a constant one first")
    path = str(video.resolve())
    if copy:
        path = f"source{video.suffix.lower()}"
        if (ws.dir / "game.json").exists():
            raise ScoutError(f"game {game_id!r} already exists")
        ws.dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(video, ws.dir / path)
    source = SourceFile(path=path, frames=info.frames, fingerprint=fingerprint(video))
    ws.create(
        GameInfo(id=game_id, kind=kind, fps=info.fps, width=info.width, height=info.height, files=[source])
    )
    return ws
