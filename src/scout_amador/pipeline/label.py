"""Prepare clips for the ball label tool."""

import tempfile
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

import polars as pl

from scout_amador.core.config import LabelPageConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.types import State, Visibility
from scout_amador.labels.store import LabelMeta, LabelStore, blank_labels, default_hit_px, for_tool
from scout_amador.review.label_server.server import LabelSession
from scout_amador.review.made_clips import MadeClips
from scout_amador.storage.workspace import Workspace
from scout_amador.video.encode import STEADY_FPS, cut, cut_steady, extract_frames, frame_at
from scout_amador.video.probe import probe

from .clip import clip_frames
from .runner import latest_runs
from .stage import read_table


def label_meta(ws: Workspace) -> LabelMeta:
    """The clip's label metadata, created with defaults the first time."""
    store, info = LabelStore(ws.labels_dir), ws.info
    if not store.has_meta():
        size = {"frames": info.frames, "fps": info.fps, "width": info.width, "height": info.height}
        store.save_meta(LabelMeta(**size, hit_px=default_hit_px(info.height)))
    return store.meta()


def extract_missing_frames(ws: Workspace, meta: LabelMeta, say: Callable[[str], None]) -> None:
    """Fill the clip's frames folder, unless every frame is already there."""
    if len(list(ws.frames_dir.glob("*.jpg"))) != meta.frames:
        say(f"extracting {meta.frames} frames")
        extract_frames(ws.videos(), ws.frames_dir)


def _positions(df: pl.DataFrame, n: int) -> list[list[float] | None]:
    out: list[list[float] | None] = [None] * n
    for f, x, y in df.select("frame", "x", "y").iter_rows():
        if x is not None and 0 <= f < n:
            out[f] = [round(x, 1), round(y, 1)]
    return out


def _said(draft: pl.DataFrame | None, n: int) -> list[str | None]:
    """What the draft says of each frame: visible, hidden, out, or None if it says nothing."""
    out: list[str | None] = [None] * n
    if draft is not None:
        for f, visibility in draft.select("frame", "visibility").iter_rows():
            if 0 <= f < n and visibility != Visibility.UNKNOWN:
                out[f] = visibility
    return out


def _game_of(ws: Workspace, say: Callable[[str], None]) -> Workspace | None:
    """The game a clip was cut from, if its video is here."""
    origin = ws.info.cut_from
    if origin is None:
        return None
    try:
        game = Workspace.open(ws.root, origin.game)
        game.videos()
    except ScoutError:
        say(f"{ws.id}: its game {origin.game} isn't here, so the video has only the clip")
        return None
    return game


def _steady_frames(seconds: float, available: int, fps: float) -> int:
    """How many frames at STEADY_FPS these seconds have, or as many as the game's available frames give."""
    # The small margin keeps a whole number from losing a frame.
    return min(clip_frames(seconds), int(available / fps * STEADY_FPS + 1e-6))


def clip_video(
    ws: Workspace, config: LabelPageConfig, say: Callable[[str], None]
) -> tuple[Callable[[Path], None], float] | None:
    """What makes the clip's video, with the seconds of its game around it, and when the clip starts in it.

    None if the clip's own video isn't here. The clip's own file is joined to the seconds around it: cut from
    the game in one go, the frames of a long clip would be one off near its end, as the two rates differ.
    """
    try:
        clip = ws.videos()
    except ScoutError as e:
        say(f"{e}, so the page has no video")
        return None
    game = _game_of(ws, say)
    if game is None:
        return lambda out: _join([], clip, [], out), 0.0

    info, frames = game.info, ws.info.frames
    first = frame_at(ws.info.cut_from.start_s, info.fps)
    stop = first + frame_at(frames / STEADY_FPS, info.fps)
    before = _steady_frames(config.before_s, first, info.fps)
    after = _steady_frames(config.after_s, max(0, info.frames - stop), info.fps)

    def make(out: Path) -> None:
        files = game.videos()  # again: the drive may be gone since the page opened
        with tempfile.TemporaryDirectory(dir=out.parent) as folder:

            def side(name: str, start: int, count: int) -> list[tuple[Path, int]]:
                if not count:
                    return []
                path = Path(folder) / f"{name}.mp4"
                cut_steady(files, path, start, count)
                return [(path, count)]

            start = first - frame_at(before / STEADY_FPS, info.fps)
            _join(side("before", start, before), ws.videos(), side("after", stop, after), out)

    return make, before / STEADY_FPS


def _join(before: list, clip: list, after: list, out: Path) -> None:
    files = [*before, *clip, *after]
    cut(files, out, 0, sum(n for _, n in files) / probe(files[0][0]).fps)


def open_labels(
    clips: Sequence[Workspace],
    start_from: str | None,
    config: LabelPageConfig,
    made: MadeClips,
    say: Callable[[str], None],
) -> list[LabelSession]:
    """One session for each clip, in the order given. Each video is made when the page first asks for it."""
    sessions = []
    for ws in {ws.id: ws for ws in clips}.values():
        found = clip_video(ws, config, say)
        if found is None:
            sessions.append(open_session(ws, start_from, say))
            continue
        make, clip_at_s = found
        video = partial(made.get, ws.id, make)
        sessions.append(open_session(ws, start_from, say, video, clip_at_s))
    return sessions


def open_session(
    ws: Workspace,
    start_from: str | None,
    say: Callable[[str], None],
    video: Callable[[], Path] | None = None,
    clip_at_s: float | None = None,
) -> LabelSession:
    """The labels of a clip. `video` makes the video that shows it, where it starts at `clip_at_s`."""
    store, meta = LabelStore(ws.labels_dir), label_meta(ws)
    drafts = store.drafts()
    if start_from is not None and start_from not in drafts:
        raise ScoutError(f"{ws.id}: no draft {start_from!r}; known: {', '.join(drafts) or 'none'}")
    extract_missing_frames(ws, meta, say)
    first = start_from or next(iter(drafts), None)
    saved = store.labels()
    labels = for_tool(saved) if saved is not None else blank_labels(meta, drafts.get(first), first or "")
    try:
        ball = read_table(latest_runs(ws)["ball"], "ball")
        # Positions the path search filled in aren't the detector's.
        detector = _positions(ball.filter(pl.col("state") == State.DETECTED.value), meta.frames)
    except ScoutError:
        detector = [None] * meta.frames  # not run yet: the tool just shows no detector marker
    static = {
        "clip": ws.id,
        "fps": meta.fps,
        "n": meta.frames,
        "width": meta.width,
        "height": meta.height,
        "draft": first,
        "said": _said(drafts.get(first), meta.frames),
        "clip_at_s": clip_at_s,
        "sources": {name: _positions(d, meta.frames) for name, d in drafts.items()},
        "detector": detector,
        "labels_path": str(store.labels_path),
    }
    return LabelSession(labels, static, store.save_labels, ws.corrections_path, ws.frames_dir, video)
