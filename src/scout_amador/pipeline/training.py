"""Build a ball model's training set from the train games, and train on it (ADR-027, and ADR-029 for WASB)."""

import hashlib
import json
import shutil
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
import polars as pl

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.detection.training import check_training_packages, train_rfdetr, training_setup
from scout_amador.detection.wasb_training import Sample, train_wasb
from scout_amador.labels.crops import Crop, choose_crops
from scout_amador.labels.export import (
    BALL_CATEGORY,
    WASB_FILE,
    read_wasb_table,
    stretches,
    to_coco,
    wasb_image,
    wasb_table,
)
from scout_amador.labels.store import LabelMeta, LabelStore
from scout_amador.labels.windows import FRAMES, Window, choose_windows
from scout_amador.storage.games import Registry
from scout_amador.storage.workspace import Workspace

from .export import COCO_FILE, replacing
from .label import extract_missing_frames
from .split import train_game

#: What was put in a training set. `train` takes no folder without it.
SET_FILE = "set.json"
#: The folders that rfdetr looks for: what it learns from, and what checks it.
SIDES = ("train", "valid")
#: The settings that decide what is in a set. The others are for the training.
SET_SETTINGS = {"every", "crop_px", "crops", "check_games", "seed"}
#: The formats of a set, as `scout export` calls them. set.json names it only for WASB.
COCO, WASB = "coco", "wasb"


class _Clip(NamedTuple):
    ws: Workspace
    game: str
    meta: LabelMeta
    labels: pl.DataFrame
    crops: list[Crop]
    #: Only for a WASB set.
    windows: tuple[Window, ...] = ()


def build_training_set(
    root: Path, target: Path, config: EngineConfig, say: Callable[[str], None], format: str = COCO
) -> dict:
    """Write crops of the reviewed frames of train games to `target`, and return what set.json says.

    Both formats have the same games on each side: they are chosen before the format matters.
    An earlier set is replaced at the end, or stays if this one is refused.
    """
    if Registry.load(root) is None:
        raise ScoutError(
            f"no game registry in {root}, so no game is known to be train; use `scout games split`"
        )
    clips = _labelled_clips(root, config, say)
    checking = _check_games({clip.game for clip in clips}, config.training.check_games)
    if format == WASB:
        clips = _with_windows(clips, checking, config, say)
        shared = config.training.model_dump(include=SET_SETTINGS - {"crop_px"})
        settings = {**shared, "window_px": config.wasb_training.window_px}
        record, write_side = {"format": WASB, "settings": settings, "sides": {}}, _write_wasb_side
    else:
        shared = config.training.model_dump(include=SET_SETTINGS)
        settings = {**shared, "ball_box_px": config.export.ball_box_px}
        record, write_side = {"settings": settings, "sides": {}}, _write_side
    for clip in clips:
        extract_missing_frames(clip.ws, clip.meta, say)

    with replacing(target) as new:
        for side in SIDES:
            mine = [clip for clip in clips if (clip.game in checking) == (side == "valid")]
            record["sides"][side] = write_side(new / side, mine)
        _write_json(new / SET_FILE, record)
    return record


def _labelled_clips(root: Path, config: EngineConfig, say: Callable[[str], None]) -> list[_Clip]:
    """Every clip of a train game that has crops to give."""
    clips, left_out = [], Counter()
    for clip_id in Workspace.ids(root):
        ws = Workspace.open(root, clip_id)
        store = LabelStore(ws.labels_dir)
        labels = store.labels()
        if labels is None or (game := train_game(ws)) is None:
            continue
        meta = store.meta()
        coco = to_coco(ws.id, labels, meta, config.export.ball_box_px)
        left_out.update(coco.left_out)
        if crops := choose_crops(ws.id, coco, config.training):
            clips.append(_Clip(ws, game, meta, labels, crops))
    if left_out:
        say(f"left out: {', '.join(f'{n} frames {reason}' for reason, n in left_out.items())}")
    return clips


def _check_games(games: set[str], count: int) -> set[str]:
    """The games that check the training: the first by the hash of their id, as in ADR-023."""
    if len(games) <= count:
        raise ScoutError(
            f"{len(games)} train games have reviewed ball labels, and training.check_games keeps {count} "
            "apart to check the training: none would be left to learn from"
        )
    return set(sorted(games, key=lambda i: hashlib.sha256(i.encode()).hexdigest())[:count])


def _with_windows(
    clips: list[_Clip], checking: set[str], config: EngineConfig, say: Callable[[str], None]
) -> list[_Clip]:
    """The clips that have windows of 3 frames to give, with them. Refuses if a side has none."""
    kept = []
    for clip in clips:
        windows = choose_windows(
            clip.ws.id,
            stretches(clip.labels)[0],
            clip.meta.width,
            clip.meta.height,
            config.wasb_training.window_px,
            config.training,
        )
        if windows:
            kept.append(clip._replace(windows=tuple(windows)))
        else:
            say(f"left out {clip.ws.id}: no {FRAMES} reviewed frames in a row to take")
    for side in SIDES:
        if not any((clip.game in checking) == (side == "valid") for clip in kept):
            raise ScoutError(f"no clip for {side}/ has {FRAMES} reviewed frames in a row, which WASB needs")
    return kept


def _read_frame(clip: _Clip, frame: int) -> np.ndarray:
    path = clip.ws.frames_dir / f"{frame}.jpg"
    picture = cv2.imread(str(path))
    if picture is None:
        raise ScoutError(f"can't read the frame {path}")
    if picture.shape[:2] != (clip.meta.height, clip.meta.width):
        raise ScoutError(f"{path} isn't {clip.meta.width}x{clip.meta.height}, the size of its labels")
    return picture


def _write_image(path: Path, picture: np.ndarray) -> None:
    if not cv2.imwrite(str(path), picture):
        raise ScoutError(f"can't write {path}")


def _about(clips: list[_Clip]) -> dict:
    return {"games": sorted({clip.game for clip in clips}), "clips": [clip.ws.id for clip in clips]}


def _write_wasb_side(folder: Path, clips: list[_Clip]) -> dict:
    """`<clip>/<window>/` for each window, in the layout of WASB's tennis reader."""
    samples = balls = 0
    for clip in clips:
        by_frame = defaultdict(list)
        for w in clip.windows:
            sample = folder / clip.ws.id / w.name
            sample.mkdir(parents=True)
            (sample / WASB_FILE).write_text(wasb_table(w.balls), encoding="utf-8")
            samples += 1
            balls += sum(ball is not None for ball in w.balls)
            for i in range(FRAMES):
                by_frame[w.first + i].append((sample / wasb_image(i), w))
        for frame, cuts in by_frame.items():
            picture = _read_frame(clip, frame)
            for path, w in cuts:
                _write_image(path, picture[w.y : w.y + w.height, w.x : w.x + w.width])
    return {**_about(clips), "samples": samples, "balls": balls}


def _write_side(folder: Path, clips: list[_Clip]) -> dict:
    folder.mkdir()
    images, annotations = [], []
    for clip in clips:
        by_frame = defaultdict(list)
        for crop in clip.crops:
            by_frame[crop.frame].append(crop)
        for frame, crops in by_frame.items():
            picture = _read_frame(clip, frame)
            for c in crops:
                _write_image(folder / c.file_name, picture[c.y : c.y + c.side, c.x : c.x + c.side])
                image_id = len(images) + 1
                images.append({"id": image_id, "file_name": c.file_name, "width": c.side, "height": c.side})
                if c.ball:
                    annotations.append(
                        {
                            "id": len(annotations) + 1,
                            "image_id": image_id,
                            "category_id": BALL_CATEGORY["id"],
                            "bbox": c.ball,
                            "area": c.ball[2] * c.ball[3],
                            "iscrowd": 0,
                        }
                    )
    content = {"images": images, "annotations": annotations, "categories": [BALL_CATEGORY]}
    _write_json(folder / COCO_FILE, content)
    return {**_about(clips), "images": len(images), "balls": len(annotations)}


def _write_json(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8")


def train(
    training_set: Path, out: Path, config: EngineConfig, say: Callable[[str], None]
) -> tuple[Path, str]:
    """Train the model that the set is for. Writes weights.pth, metrics.csv, and training.json last.

    Gives the weights, and the name of the model for `scout bench`.
    """
    record, samples = _read_set(training_set)
    if out.exists():
        raise ScoutError(f"{out} already exists; give a new folder, so that no weights are overwritten")
    if samples is None:
        check_training_packages()

    out.mkdir(parents=True)
    weights, device = out / "weights.pth", config.detect.device
    if samples is None:
        best, metrics = train_rfdetr(training_set, out / "rfdetr", config.training, device)
        shutil.move(best, weights)
        shutil.copyfile(metrics, out / "metrics.csv")
        model, name = "rfdetr-small", "rfdetr-small@1280"
        settings = config.training.model_dump(exclude=SET_SETTINGS - {"seed"})
        packages = ("scout-amador", "rfdetr", "torch", "pytorch-lightning")
    else:
        c, workers, seed = config.wasb_training, config.training.workers, config.training.seed
        train_wasb(samples["train"], samples["valid"], out, c, workers, seed, device, say)
        model, name = "wasb", f"wasb@{record['settings']['window_px']}"
        settings = {**c.model_dump(exclude={"window_px"}), "workers": workers, "seed": seed}
        packages = ("scout-amador", "torch", "opencv-python")
    with open(weights, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    _write_json(
        out / "training.json",
        {
            "model": model,
            "weights_sha256": digest,
            "settings": settings,
            "setup": training_setup(device, packages),
            "set": record,
        },
    )
    return weights, f"{name}:{weights}"


def _read_set(folder: Path) -> tuple[dict, dict[str, list[Sample]] | None]:
    """What set.json says, once everything it counts is there, and the samples of each side of a WASB set."""
    try:
        record = json.loads((folder / SET_FILE).read_text(encoding="utf-8"))
        format = record.get("format", COCO)
        if format == WASB:
            window = record["settings"]["window_px"]
            if not isinstance(window, int):
                raise ValueError(f"its windows are {window!r} pixels wide")
            return record, {side: _read_samples(folder, side, record) for side in SIDES}
        if format != COCO:
            raise ValueError(f"unknown format {format!r}")
        for side in SIDES:
            content = json.loads((folder / side / COCO_FILE).read_text(encoding="utf-8"))
            names = [image["file_name"] for image in content["images"]]
            missing = [name for name in names if not (folder / side / name).is_file()]
            if missing or len(names) != record["sides"][side]["images"]:
                raise ScoutError(f"the training set {folder} isn't complete: {side}/ lacks images")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ScoutError(f"{folder} isn't a folder that `scout training-set` wrote: {e}") from e
    return record, None


def _read_samples(folder: Path, side: str, record: dict) -> list[Sample]:
    samples = []
    for sample in sorted(p for p in (folder / side).glob("*/*") if p.is_dir()):
        images, table = [sample / wasb_image(i) for i in range(FRAMES)], sample / WASB_FILE
        if missing := [p for p in (*images, table) if not p.is_file()]:
            raise ScoutError(f"the training set {folder} isn't complete: {missing[0]} is missing")
        balls = read_wasb_table(table.read_text(encoding="utf-8"))
        if len(balls) != FRAMES:
            raise ScoutError(f"the training set {folder} isn't complete: {table} hasn't {FRAMES} rows")
        samples.append(Sample(images, balls))
    if not samples or len(samples) != record["sides"][side]["samples"]:
        raise ScoutError(f"the training set {folder} isn't complete: {side}/ lacks samples")
    return samples
