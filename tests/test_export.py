"""`scout export <clip>`: reviewed ball labels as a COCO folder for box detectors (ADR-018).

The folder is read back with supervision's own COCO reader, not with a reader of ours.
"""

import json
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.core.errors import ScoutError
from scout_amador.labels.store import LabelMeta, LabelStore
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FRAMES = 12
WIDTH, HEIGHT = 320, 240
# Frame n has its ball at POS[n]: a bright dot in the JPEG, and a reviewed visible label at the same place.
POS = {n: (20.0 + 10 * n, 30.0 + 5 * n) for n in range(FRAMES)}


def _clip(root: Path) -> Workspace:
    ws = Workspace(root, "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=10.0, width=WIDTH, height=HEIGHT, files=[source]))
    ws.frames_dir.mkdir()
    for n, (x, y) in POS.items():
        image = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        cv2.circle(image, (round(x), round(y)), 3, (255, 255, 255), -1)
        cv2.imwrite(str(ws.frames_dir / f"{n}.jpg"), image)
    store = LabelStore(ws.labels_dir)
    store.save_meta(
        LabelMeta(frames=FRAMES, fps=10.0, width=WIDTH, height=HEIGHT, hit_px=20.0 * HEIGHT / 1080)
    )
    store.save_labels(
        [
            {
                "frame": n,
                "time_s": n / 10,
                "x": x,
                "y": y,
                "visibility": "visible",
                "status": "confirmed",
                "source": "manual",
            }
            for n, (x, y) in POS.items()
        ]
    )
    return ws


def test_export_writes_a_coco_folder_where_a_reader_finds_each_ball(tmp_path: Path, monkeypatch):
    import supervision as sv

    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    _clip(tmp_path)

    result = CliRunner().invoke(app, ["export", "clip1"])
    assert result.exit_code == 0, " ".join(result.output.split())

    folder = tmp_path / "games" / "clip1" / "export" / "coco"
    dataset = sv.DetectionDataset.from_coco(str(folder), str(folder / "_annotations.coco.json"))
    assert len(dataset) == FRAMES
    found = set()
    for path, image, detections in dataset:
        n = int(Path(path).stem.rsplit("-", 1)[1])  # <clip>-<frame>.jpg
        x, y = POS[n]
        assert len(detections) == 1
        x1, y1, x2, y2 = detections.xyxy[0]
        assert (x1 + x2) / 2 == pytest.approx(x, abs=0.01)
        assert (y1 + y2) / 2 == pytest.approx(y, abs=0.01)
        assert image[round(y), round(x)].mean() > 200  # the ball is in the image the reader gives
        found.add(n)
    assert found == set(POS)


def test_export_wasb_writes_a_folder_wasb_reader_opens(tmp_path: Path, monkeypatch):
    from wasb_reader import open_export

    ws = _clip(tmp_path)
    result = _export(tmp_path, monkeypatch, "--format", "wasb")
    assert result.exit_code == 0, " ".join(result.output.split())

    tennis = open_export(ws.export_dir / "wasb", "clip1")
    assert len(tennis.train) == FRAMES - 2  # every window of 3 consecutive frames
    for window in tennis.train:
        assert len(window["frames"]) == len(window["annos"]) == 3
        for path, anno in zip(window["frames"], window["annos"], strict=True):
            path = Path(path)
            n = int(path.parent.name) + int(path.stem)  # the folder's first frame + the file's number
            center = anno["center"]
            assert center.is_visible
            assert (center.x, center.y) == pytest.approx(POS[n], abs=0.01)
            image = cv2.imread(str(path))
            assert image[round(center.y), round(center.x)].mean() > 200  # the ball is in the image


def _row(n: int, **change) -> dict:
    x, y = POS[n]
    row = {"frame": n, "time_s": n / 10, "x": x, "y": y}
    return {**row, "visibility": "visible", "status": "confirmed", "source": "manual", **change}


def _relabel(ws: Workspace, changes: dict[int, dict]) -> None:
    LabelStore(ws.labels_dir).save_labels([_row(n, **changes.get(n, {})) for n in POS])


def _export(root: Path, monkeypatch, *options: str):
    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(root))
    return CliRunner().invoke(app, ["export", "clip1", *options])


def _boxes(folder: Path) -> dict[int, np.ndarray]:
    """The boxes of each exported frame, as supervision reads them."""
    import supervision as sv

    dataset = sv.DetectionDataset.from_coco(str(folder), str(folder / "_annotations.coco.json"))
    assert dataset.classes == ["ball"]
    return {int(Path(p).stem.rsplit("-", 1)[1]): d.xyxy for p, d in dataset.annotations.items()}


def _files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.mark.footage
def test_clip01_exports_with_every_ball_where_its_label_is(clip01: Workspace, tmp_path: Path):
    from scout_amador.core.config import load_config
    from scout_amador.pipeline.export import export_coco

    export_coco(clip01, load_config().export, tmp_path / "coco", lambda _: None)

    labels = LabelStore(clip01.labels_dir).labels()
    boxes = _boxes(tmp_path / "coco")
    assert set(boxes) == set(labels["frame"])
    for n, x, y in labels.select("frame", "x", "y").iter_rows():
        ((x1, y1, x2, y2),) = boxes[n]
        assert ((x1 + x2) / 2, (y1 + y2) / 2) == pytest.approx((x, y), abs=0.01)


@pytest.mark.parametrize(("height", "side"), [(1080, 16), (540, 8)])
def test_the_box_is_a_square_scaled_to_the_frame_height(height: int, side: float):
    from scout_amador.core.config import load_config
    from scout_amador.core.schemas import table
    from scout_amador.labels.export import to_coco

    meta = LabelMeta(frames=1, fps=10.0, width=1920, height=height, hit_px=20.0)
    labels = table("ball_labels", [{**_row(0), "state": "reviewed"}])
    coco = to_coco("clip1", labels, meta, load_config().export.ball_box_px)
    x, y = POS[0]
    assert coco.content["annotations"][0]["bbox"] == [x - side / 2, y - side / 2, side, side]
    assert coco.content["annotations"][0]["area"] == side * side


def test_the_box_size_is_a_setting(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    settings = tmp_path / "box.yaml"
    settings.write_text("export: {ball_box_px: 45}\n")
    assert _export(tmp_path, monkeypatch, "--config", str(settings)).exit_code == 0
    for ((x1, y1, x2, y2),) in _boxes(ws.export_dir / "coco").values():
        assert (x2 - x1, y2 - y1) == pytest.approx((10, 10), abs=0.01)  # 45 x 240 / 1080


@pytest.mark.parametrize("size", ["0", "-1", ".inf", ".nan"])
def test_a_box_without_a_real_size_is_refused(tmp_path: Path, monkeypatch, size: str):
    ws = _clip(tmp_path)
    settings = tmp_path / "box.yaml"
    settings.write_text(f"export: {{ball_box_px: {size}}}\n")
    result = _export(tmp_path, monkeypatch, "--config", str(settings))
    assert isinstance(result.exception, ScoutError)
    assert "ball_box_px" in str(result.exception)
    assert not ws.export_dir.exists()


def test_a_box_over_the_edge_keeps_its_centre_on_the_label(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, {0: {"x": 0.0, "y": 0.0}})
    assert _export(tmp_path, monkeypatch).exit_code == 0
    ((x1, y1, x2, y2),) = _boxes(ws.export_dir / "coco")[0]
    assert x1 < 0 < x2
    assert ((x1 + x2) / 2, (y1 + y2) / 2) == pytest.approx((0, 0), abs=0.01)


def test_only_what_a_person_settled_is_exported(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    no_position = {"x": "", "y": ""}
    _relabel(
        ws,
        {
            1: {"visibility": "hidden", **no_position},
            2: {"visibility": "hidden"},  # the last place it was seen: still no ball to find
            3: {"visibility": "out", **no_position},
            4: {"status": "draft"},
            5: {"status": "draft", "visibility": "unknown"},
            6: {"visibility": "unknown"},
            7: no_position,
            8: {"status": "corrected"},
        },
    )
    result = _export(tmp_path, monkeypatch)
    assert result.exit_code == 0
    boxes = _boxes(ws.export_dir / "coco")
    assert {n: len(b) for n, b in boxes.items()} == {0: 1, 1: 0, 2: 0, 3: 0, 8: 1, 9: 1, 10: 1, 11: 1}
    assert "wrote 8 images and 5 boxes" in result.output
    assert (
        "left out 4 frames: 2 not reviewed, 1 visibility unknown, 1 visible without a position"
        in result.output
    )


def test_a_clip_whose_ball_is_never_visible_exports_images_only(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, {n: {"visibility": "out", "x": "", "y": ""} for n in POS})
    assert _export(tmp_path, monkeypatch).exit_code == 0
    assert {n: len(b) for n, b in _boxes(ws.export_dir / "coco").items()} == dict.fromkeys(POS, 0)


@pytest.mark.parametrize("problem", ["no labels", "nothing reviewed", "a frame is missing"])
def test_a_refused_export_leaves_the_earlier_one(tmp_path: Path, monkeypatch, problem: str):
    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch).exit_code == 0
    if problem == "no labels":
        LabelStore(ws.labels_dir).labels_path.unlink()
    elif problem == "nothing reviewed":
        _relabel(ws, {n: {"status": "draft"} for n in POS})
    else:  # the number of files is right, so nothing is extracted
        (ws.frames_dir / "3.jpg").rename(ws.frames_dir / "99.jpg")
    before = _files(ws.dir)

    result = _export(tmp_path, monkeypatch)
    assert isinstance(result.exception, ScoutError)
    if problem == "a frame is missing":
        assert "3.jpg" in str(result.exception)
    else:
        assert "'clip1'" in str(result.exception)
        assert "scout label clip1" in str(result.exception)
    assert _files(ws.dir) == before


@pytest.mark.parametrize("problem", ["no labels", "nothing reviewed"])
def test_a_refused_first_export_writes_nothing(tmp_path: Path, monkeypatch, problem: str):
    ws = _clip(tmp_path)
    if problem == "no labels":
        LabelStore(ws.labels_dir).labels_path.unlink()
    else:
        _relabel(ws, {n: {"status": "draft"} for n in POS})
    assert isinstance(_export(tmp_path, monkeypatch).exception, ScoutError)
    assert not ws.export_dir.exists()


def test_exporting_again_replaces_the_earlier_export(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch).exit_code == 0
    _relabel(ws, {5: {"status": "draft"}})
    labels, frames = _files(ws.labels_dir), _files(ws.frames_dir)

    assert _export(tmp_path, monkeypatch).exit_code == 0
    folder = ws.export_dir / "coco"
    listed = {i["file_name"] for i in json.loads((folder / "_annotations.coco.json").read_text())["images"]}
    assert listed == {f"clip1-{n}.jpg" for n in POS if n != 5}
    assert set(_files(ws.export_dir)) == {f"coco/{name}" for name in listed | {"_annotations.coco.json"}}
    assert (_files(ws.labels_dir), _files(ws.frames_dir)) == (labels, frames)


@pytest.mark.parametrize("where", ["copying", "swapping"])
def test_an_interrupted_export_leaves_the_earlier_one(tmp_path: Path, monkeypatch, where: str):
    from scout_amador.core.config import load_config
    from scout_amador.pipeline import export

    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch).exit_code == 0
    before = _files(ws.export_dir)
    _relabel(ws, {5: {"status": "draft"}})

    copy, rename = shutil.copyfile, Path.rename

    def stop_copying(src, dst):
        if Path(src).name == "7.jpg":
            raise KeyboardInterrupt
        return copy(src, dst)

    def stop_swapping(self, target):
        if self.name == "coco.new":
            raise KeyboardInterrupt
        return rename(self, target)

    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        if where == "copying":
            m.setattr(export.shutil, "copyfile", stop_copying)
        else:
            m.setattr(Path, "rename", stop_swapping)
        export.export_coco(ws, load_config().export, ws.export_dir / "coco", lambda _: None)
    assert _files(ws.export_dir) == before

    # What a killed run leaves behind doesn't get into the next export.
    (ws.export_dir / "coco.new").mkdir()
    (ws.export_dir / "coco.new" / "stray.jpg").write_bytes(b"")
    assert _export(tmp_path, monkeypatch).exit_code == 0
    assert len(_files(ws.export_dir)) == FRAMES  # 11 images and the JSON
