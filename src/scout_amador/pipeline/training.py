"""Build the ball detector's training set from the train games, and train on it (ADR-027)."""

import hashlib
import json
import shutil
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

import cv2

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.detection.training import check_training_packages, train_rfdetr, training_setup
from scout_amador.labels.crops import Crop, choose_crops
from scout_amador.labels.export import BALL_CATEGORY, to_coco
from scout_amador.labels.store import LabelMeta, LabelStore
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


class _Clip(NamedTuple):
    ws: Workspace
    game: str
    meta: LabelMeta
    crops: list[Crop]


def build_training_set(root: Path, target: Path, config: EngineConfig, say: Callable[[str], None]) -> dict:
    """Write crops of the reviewed frames of train games to `target`, and return what set.json says.

    An earlier set is replaced at the end, or stays if this one is refused.
    """
    if Registry.load(root) is None:
        raise ScoutError(
            f"no game registry in {root}, so no game is known to be train; use `scout games split`"
        )
    clips = _labelled_clips(root, config, say)
    checking = _check_games({clip.game for clip in clips}, config.training.check_games)
    for clip in clips:
        extract_missing_frames(clip.ws, clip.meta, say)

    c = config.training
    settings = {**c.model_dump(include=SET_SETTINGS), "ball_box_px": config.export.ball_box_px}
    record = {"settings": settings, "sides": {}}
    with replacing(target) as new:
        for side in SIDES:
            mine = [clip for clip in clips if (clip.game in checking) == (side == "valid")]
            record["sides"][side] = _write_side(new / side, mine)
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
            clips.append(_Clip(ws, game, meta, crops))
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


def _write_side(folder: Path, clips: list[_Clip]) -> dict:
    folder.mkdir()
    images, annotations = [], []
    for clip in clips:
        by_frame = defaultdict(list)
        for crop in clip.crops:
            by_frame[crop.frame].append(crop)
        for frame, crops in by_frame.items():
            path = clip.ws.frames_dir / f"{frame}.jpg"
            picture = cv2.imread(str(path))
            if picture is None:
                raise ScoutError(f"can't read the frame {path}")
            if picture.shape[:2] != (clip.meta.height, clip.meta.width):
                raise ScoutError(f"{path} isn't {clip.meta.width}x{clip.meta.height}, the size of its labels")
            for c in crops:
                if not cv2.imwrite(
                    str(folder / c.file_name), picture[c.y : c.y + c.side, c.x : c.x + c.side]
                ):
                    raise ScoutError(f"can't write {folder / c.file_name}")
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
    return {
        "games": sorted({clip.game for clip in clips}),
        "clips": [clip.ws.id for clip in clips],
        "images": len(images),
        "balls": len(annotations),
    }


def _write_json(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, indent=1) + "\n", encoding="utf-8")


def train(training_set: Path, out: Path, config: EngineConfig) -> Path:
    """Train on what `build_training_set` wrote. Writes weights.pth, metrics.csv, and training.json last."""
    record = _read_set(training_set)
    if out.exists():
        raise ScoutError(f"{out} already exists; give a new folder, so that no weights are overwritten")
    check_training_packages()

    out.mkdir(parents=True)
    best, metrics = train_rfdetr(training_set, out / "rfdetr", config.training, config.detect.device)
    weights = out / "weights.pth"
    shutil.move(best, weights)
    shutil.copyfile(metrics, out / "metrics.csv")
    with open(weights, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    _write_json(
        out / "training.json",
        {
            "model": "rfdetr-small",
            "weights_sha256": digest,
            "settings": config.training.model_dump(exclude=SET_SETTINGS - {"seed"}),
            "setup": training_setup(config.detect.device),
            "set": record,
        },
    )
    return weights


def _read_set(folder: Path) -> dict:
    """What set.json says, once every image it counts is there."""
    try:
        record = json.loads((folder / SET_FILE).read_text(encoding="utf-8"))
        for side in SIDES:
            content = json.loads((folder / side / COCO_FILE).read_text(encoding="utf-8"))
            names = [image["file_name"] for image in content["images"]]
            missing = [name for name in names if not (folder / side / name).is_file()]
            if missing or len(names) != record["sides"][side]["images"]:
                raise ScoutError(f"the training set {folder} isn't complete: {side}/ lacks images")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ScoutError(f"{folder} isn't a folder that `scout training-set` wrote: {e}") from e
    return record
