"""Write a clip's reviewed ball labels, with their frames, as a folder to train on."""

import json
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import polars as pl

from scout_amador.core.config import ExportConfig
from scout_amador.core.errors import ScoutError
from scout_amador.labels.export import Coco, Wasb, to_coco, to_wasb
from scout_amador.labels.store import LabelMeta, LabelStore
from scout_amador.storage.workspace import Workspace

from .label import extract_missing_frames
from .split import refuse_unless_train

#: The name RF-DETR looks for, in the same folder as the images.
COCO_FILE = "_annotations.coco.json"


def export_coco(ws: Workspace, config: ExportConfig, target: Path, say: Callable[[str], None]) -> Coco:
    """Write the images and one COCO file to `target`, replacing an earlier export at the end."""
    labels, meta = _read_labels(ws)
    coco = to_coco(ws.id, labels, meta, config.ball_box_px)
    text = json.dumps(coco.content, indent=1) + "\n"
    _write(ws, meta, target, coco.images, {COCO_FILE: text}, say)
    return coco


def export_wasb(ws: Workspace, target: Path, say: Callable[[str], None]) -> Wasb:
    """Write the images and tables that WASB's tennis reader opens to `target`, like `export_coco`."""
    labels, meta = _read_labels(ws)
    wasb = to_wasb(ws.id, labels)
    _write(ws, meta, target, wasb.images, wasb.tables, say)
    return wasb


def _read_labels(ws: Workspace) -> tuple[pl.DataFrame, LabelMeta]:
    refuse_unless_train(ws)
    store = LabelStore(ws.labels_dir)
    labels = store.labels()
    if labels is None:
        raise ScoutError(f"{ws.id!r} has no ball labels; use `scout label {ws.id}`")
    return labels, store.meta()


def _write(
    ws: Workspace,
    meta: LabelMeta,
    target: Path,
    images: dict[str, int],
    texts: dict[str, str],
    say: Callable[[str], None],
) -> None:
    """Fill `target` with frames and text files, by their path in it. It changes only once all is written."""
    if not images:
        raise ScoutError(f"{ws.id!r} has no reviewed frame to export; use `scout label {ws.id}`")
    extract_missing_frames(ws, meta, say)
    missing = [n for n in images.values() if not (ws.frames_dir / f"{n}.jpg").is_file()]
    if missing:
        raise ScoutError(
            f"{len(missing)} reviewed frames have no image in {ws.frames_dir}, such as {missing[0]}.jpg"
        )

    with replacing(target) as new:
        for folder in {(new / path).parent for path in [*images, *texts]}:
            folder.mkdir(parents=True, exist_ok=True)
        for path, n in images.items():
            shutil.copyfile(ws.frames_dir / f"{n}.jpg", new / path)
        for path, text in texts.items():
            (new / path).write_text(text, encoding="utf-8")


@contextmanager
def replacing(target: Path) -> Iterator[Path]:
    """An empty folder to fill, which takes the place of `target` at the end. On an error `target` stays."""
    new = target.with_name(f"{target.name}.new")
    shutil.rmtree(new, ignore_errors=True)  # left by a run that was interrupted
    new.mkdir(parents=True)
    try:
        yield new
        _replace(target, new)
    finally:
        shutil.rmtree(new, ignore_errors=True)


def _replace(target: Path, new: Path) -> None:
    """Put the folder `new` in the place of `target`. If that fails, `target` is as it was."""
    if not target.exists():
        new.rename(target)
        return
    old = target.with_name(f"{target.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    target.rename(old)
    try:
        new.rename(target)
    except BaseException:
        old.rename(target)
        raise
    shutil.rmtree(old)
