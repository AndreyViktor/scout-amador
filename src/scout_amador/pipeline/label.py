"""Prepare a clip for the ball label tool."""

from collections.abc import Callable

import polars as pl

from scout_amador.core.errors import ScoutError
from scout_amador.core.types import State
from scout_amador.labels.store import LabelMeta, LabelStore, blank_labels, default_hit_px, for_tool
from scout_amador.review.label_server.server import LabelSession
from scout_amador.storage.workspace import Workspace
from scout_amador.video.encode import extract_frames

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


def open_session(ws: Workspace, start_from: str | None, say: Callable[[str], None]) -> LabelSession:
    store, meta = LabelStore(ws.labels_dir), label_meta(ws)
    extract_missing_frames(ws, meta, say)
    drafts = store.drafts()
    if start_from is not None and start_from not in drafts:
        raise ScoutError(f"no draft {start_from!r}; known: {', '.join(drafts) or 'none'}")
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
        "sources": {name: _positions(d, meta.frames) for name, d in drafts.items()},
        "detector": detector,
        "labels_path": str(store.labels_path),
    }
    return LabelSession(labels, static, store.save_labels, ws.corrections_path, ws.frames_dir)
