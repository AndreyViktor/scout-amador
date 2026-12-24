"""Add a video, in one file or several, to the data folder as a game or a clip."""

import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import CutFrom, GameInfo, SourceFile, Workspace, fingerprint
from scout_amador.video.probe import VideoInfo, probe


def _check(videos: Sequence[Path]) -> tuple[list[VideoInfo], list[str]]:
    """Properties and fingerprints of files that can be one timeline. Any other set is refused."""
    infos: list[VideoInfo] = []
    prints: list[str] = []
    for video in videos:
        info = probe(video)
        if not info.constant_rate:
            # Frame / fps would drift, and seeking to a chunk would land on the wrong frame.
            raise ScoutError(f"{video.name} has an uneven frame rate; re-encode it at a constant one first")
        first = infos[0] if infos else info
        if (info.width, info.height) != (first.width, first.height):
            raise ScoutError(
                f"{video.name} is {info.width}x{info.height}, "
                f"but {videos[0].name} is {first.width}x{first.height}"
            )
        if info.fps != first.fps:
            raise ScoutError(f"{video.name} has {info.fps:.6g} fps, but {videos[0].name} has {first.fps:.6g}")
        mark = fingerprint(video)
        if mark in prints:
            raise ScoutError(f"{video.name} is the same video as {videos[prints.index(mark)].name}")
        infos.append(info)
        prints.append(mark)
    return infos, prints


def register(
    root: Path,
    game_id: str,
    video: Path | Sequence[Path],
    kind: Literal["game", "clip"],
    copy: bool = False,
    cut_from: CutFrom | None = None,
) -> Workspace:
    """Add a game. Several files are given in playing order, and nothing is written if one is refused."""
    ws = Workspace(root, game_id)
    videos = [video] if isinstance(video, Path) else list(video)
    if not videos:
        raise ScoutError("no video given")
    infos, prints = _check(videos)
    paths = [str(v.resolve()) for v in videos]
    if copy:
        numbers = [""] if len(videos) == 1 else [f"-{i}" for i in range(1, len(videos) + 1)]
        paths = [f"source{n}{v.suffix.lower()}" for n, v in zip(numbers, videos, strict=True)]
        if (ws.dir / "game.json").exists():
            raise ScoutError(f"game {game_id!r} already exists")
        ws.dir.mkdir(parents=True, exist_ok=True)
        for v, path in zip(videos, paths, strict=True):
            shutil.copyfile(v, ws.dir / path)
    files = [
        SourceFile(path=path, frames=info.frames, fingerprint=mark)
        for path, info, mark in zip(paths, infos, prints, strict=True)
    ]
    first = infos[0]
    ws.create(
        GameInfo(
            id=game_id,
            kind=kind,
            fps=first.fps,
            width=first.width,
            height=first.height,
            files=files,
            cut_from=cut_from,
        )
    )
    return ws
