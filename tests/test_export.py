"""`scout export <clip>`: reviewed ball labels as a folder to train on, for box detectors or for WASB.

Each folder is read back with somebody else's reader, not with one of ours: supervision's for COCO,
and WASB's own for WASB (wasb_reader.py).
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
from scout_amador.storage.games import RegisteredGame, Registry
from scout_amador.storage.workspace import CutFrom, GameInfo, SourceFile, Workspace

FRAMES = 12
WIDTH, HEIGHT = 320, 240
# Frame n has its ball at POS[n]: a bright dot in the JPEG, and a reviewed visible label at the same place.
POS = {n: (20.0 + 10 * n, 30.0 + 5 * n) for n in range(FRAMES)}
# Made-up games, one of each place. Their dates say nothing about the real split.
TRAIN, TUNE, HOLDOUT = "2027-01-04", "2027-01-05", "2027-01-11"


def _clip(root: Path, cut_from: str | None = None) -> Workspace:
    ws = Workspace(root, "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    cut = CutFrom(game=cut_from, start_s=0.0) if cut_from else None
    ws.create(
        GameInfo(id="clip1", kind="clip", fps=10.0, width=WIDTH, height=HEIGHT, files=[source], cut_from=cut)
    )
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


def _stretches(root: Path) -> dict[int, list[tuple[float, float] | None]]:
    """For each stretch, by its first frame: the ball of every frame, as WASB reads it. None: not visible."""
    from wasb_reader import open_export

    return {
        int(stretch): [c.xy if c.is_visible else None for c in centers.values()]
        for (_, stretch), centers in open_export(root, "clip1").train_clip_gts.items()
    }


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


@pytest.mark.footage
def test_clip01_exports_to_wasb_with_every_ball_where_its_label_is(clip01: Workspace, tmp_path: Path):
    from wasb_reader import open_export

    from scout_amador.pipeline.export import export_wasb

    export_wasb(clip01, tmp_path / "wasb", lambda _: None)

    found = {}
    for centers in open_export(tmp_path / "wasb", "clip01").train_clip_gts.values():
        for path, center in centers.items():
            path = Path(path)
            n = int(path.parent.name) + int(path.stem)
            assert path.read_bytes() == (clip01.frames_dir / f"{n}.jpg").read_bytes()
            assert center.is_visible
            found[n] = center.xy
    labels = LabelStore(clip01.labels_dir).labels()
    assert set(found) == set(labels["frame"])
    for n, x, y in labels.select("frame", "x", "y").iter_rows():
        assert found[n] == pytest.approx((x, y), abs=0.01)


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


#: One label of each kind. Frames 0 to 3 and 8 to 11 can be exported.
NO_POSITION = {"x": "", "y": ""}
EACH_KIND = {
    1: {"visibility": "hidden", **NO_POSITION},
    2: {"visibility": "hidden"},  # the last place it was seen: still no ball to find
    3: {"visibility": "out", **NO_POSITION},
    4: {"status": "draft"},
    5: {"status": "draft", "visibility": "unknown"},
    6: {"visibility": "unknown"},
    7: NO_POSITION,
    8: {"status": "corrected"},
}
LEFT_OUT = "left out 4 frames: 2 not reviewed, 1 visibility unknown, 1 visible without a position"


def test_only_what_a_person_settled_is_exported(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, EACH_KIND)
    result = _export(tmp_path, monkeypatch)
    assert result.exit_code == 0
    boxes = _boxes(ws.export_dir / "coco")
    assert {n: len(b) for n, b in boxes.items()} == {0: 1, 1: 0, 2: 0, 3: 0, 8: 1, 9: 1, 10: 1, 11: 1}
    assert "wrote 8 images and 5 boxes" in result.output
    assert LEFT_OUT in result.output


def test_wasb_gets_the_same_frames_and_no_position_for_a_ball_that_is_not_visible(
    tmp_path: Path, monkeypatch
):
    ws = _clip(tmp_path)
    _relabel(ws, EACH_KIND)
    result = _export(tmp_path, monkeypatch, "--format", "wasb")
    assert result.exit_code == 0
    folder = ws.export_dir / "wasb"
    assert _stretches(folder) == {0: [POS[0], None, None, None], 8: [POS[8], POS[9], POS[10], POS[11]]}
    table = (folder / "clip1" / "000000" / "Label.csv").read_text().splitlines()
    assert table[2:] == ["000001.jpg,0,,", "000002.jpg,0,,", "000003.jpg,0,,"]
    assert "wrote 8 images, 5 with a ball, in 2 stretches" in result.output
    assert LEFT_OUT in result.output


def test_no_wasb_window_crosses_a_frame_that_was_left_out(tmp_path: Path, monkeypatch):
    from wasb_reader import open_export

    ws = _clip(tmp_path)
    _relabel(ws, {n: {"status": "draft"} for n in (0, 5, 7)})
    assert _export(tmp_path, monkeypatch, "--format", "wasb").exit_code == 0
    folder = ws.export_dir / "wasb"
    assert _stretches(folder) == {
        1: [POS[n] for n in (1, 2, 3, 4)],
        6: [POS[6]],  # too short for a window
        8: [POS[n] for n in (8, 9, 10, 11)],
    }
    windows = []
    for window in open_export(folder, "clip1").train:
        paths = [Path(p) for p in window["frames"]]
        frames = [int(p.parent.name) + int(p.stem) for p in paths]
        assert [a["center"].xy for a in window["annos"]] == [POS[n] for n in frames]
        # Each image is a copy of the frame that its path stands for.
        assert [p.read_bytes() for p in paths] == [(ws.frames_dir / f"{n}.jpg").read_bytes() for n in frames]
        windows.append(frames)
    assert windows == [[1, 2, 3], [2, 3, 4], [8, 9, 10], [9, 10, 11]]


def test_a_ball_in_the_corner_is_a_ball_for_wasb(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, {0: {"x": 0.0, "y": 0.0}})
    assert _export(tmp_path, monkeypatch, "--format", "wasb").exit_code == 0
    assert _stretches(ws.export_dir / "wasb")[0][0] == (0, 0)


@pytest.mark.parametrize(("first", "second"), [("coco", "wasb"), ("wasb", "coco")])
def test_one_format_leaves_the_other_alone(tmp_path: Path, monkeypatch, first: str, second: str):
    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch, "--format", first).exit_code == 0
    before = _files(ws.export_dir / first)
    _relabel(ws, {5: {"status": "draft"}})
    assert _export(tmp_path, monkeypatch, "--format", second).exit_code == 0
    assert _files(ws.export_dir / first) == before
    assert {p.name for p in ws.export_dir.iterdir()} == {first, second}


def test_coco_is_the_format_when_none_is_named(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch).exit_code == 0
    unnamed = _files(ws.export_dir)
    assert _export(tmp_path, monkeypatch, "--format", "coco").exit_code == 0
    assert _files(ws.export_dir) == unnamed


def test_an_unknown_format_is_refused(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    result = _export(tmp_path, monkeypatch, "--format", "yolo")
    assert result.exit_code == 2
    assert "yolo" in result.output
    assert not ws.export_dir.exists()


def test_a_clip_whose_ball_is_never_visible_exports_images_only(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, {n: {"visibility": "out", "x": "", "y": ""} for n in POS})
    assert _export(tmp_path, monkeypatch).exit_code == 0
    assert {n: len(b) for n, b in _boxes(ws.export_dir / "coco").items()} == dict.fromkeys(POS, 0)


def test_wasb_opens_a_clip_whose_ball_is_never_visible(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, {n: {"visibility": "out", **NO_POSITION} for n in POS})
    assert _export(tmp_path, monkeypatch, "--format", "wasb").exit_code == 0
    with pytest.warns(RuntimeWarning):  # WASB averages how far the ball moves, and here it never does
        assert _stretches(ws.export_dir / "wasb") == {0: [None] * FRAMES}


both_formats = pytest.mark.parametrize("format", ["coco", "wasb"])


@both_formats
@pytest.mark.parametrize("problem", ["no labels", "nothing reviewed", "a frame is missing"])
def test_a_refused_export_leaves_the_earlier_one(tmp_path: Path, monkeypatch, problem: str, format: str):
    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch, "--format", format).exit_code == 0
    if problem == "no labels":
        LabelStore(ws.labels_dir).labels_path.unlink()
    elif problem == "nothing reviewed":
        _relabel(ws, {n: {"status": "draft"} for n in POS})
    else:  # the number of files is right, so nothing is extracted
        (ws.frames_dir / "3.jpg").rename(ws.frames_dir / "99.jpg")
    before = _files(ws.dir)

    result = _export(tmp_path, monkeypatch, "--format", format)
    assert isinstance(result.exception, ScoutError)
    if problem == "a frame is missing":
        assert "3.jpg" in str(result.exception)
    else:
        assert "'clip1'" in str(result.exception)
        assert "scout label clip1" in str(result.exception)
    assert _files(ws.dir) == before


@both_formats
@pytest.mark.parametrize("problem", ["no labels", "nothing reviewed"])
def test_a_refused_first_export_writes_nothing(tmp_path: Path, monkeypatch, problem: str, format: str):
    ws = _clip(tmp_path)
    if problem == "no labels":
        LabelStore(ws.labels_dir).labels_path.unlink()
    else:
        _relabel(ws, {n: {"status": "draft"} for n in POS})
    assert isinstance(_export(tmp_path, monkeypatch, "--format", format).exception, ScoutError)
    assert not ws.export_dir.exists()


def _registry(root: Path) -> None:
    places = [(TRAIN, "train"), (TUNE, "tune"), (HOLDOUT, "holdout")]
    Registry(games=[RegisteredGame(id=game, place=place, files=[]) for game, place in places]).save(root)


@both_formats
@pytest.mark.parametrize(("cut_from", "kind"), [(TUNE, "tune"), (HOLDOUT, "holdout")])
def test_a_clip_of_a_tune_or_holdout_game_is_refused_and_nothing_is_written(
    tmp_path: Path, monkeypatch, cut_from: str, kind: str, format: str
):
    ws = _clip(tmp_path, cut_from=cut_from)
    _registry(tmp_path)
    before = _files(tmp_path)

    result = _export(tmp_path, monkeypatch, "--format", format)
    assert isinstance(result.exception, ScoutError), f"export did not refuse a clip of a {kind} game"
    assert f"'clip1' is from {cut_from}, a {kind} game" in str(result.exception)
    assert _files(tmp_path) == before
    assert not ws.export_dir.exists()


@both_formats
@pytest.mark.parametrize("cut_from", [None, TRAIN])
def test_a_train_clip_and_a_clip_outside_the_split_still_export(
    tmp_path: Path, monkeypatch, cut_from: str | None, format: str
):
    _clip(tmp_path, cut_from=cut_from)
    _registry(tmp_path)

    result = _export(tmp_path, monkeypatch, "--format", format)
    assert result.exit_code == 0
    assert f"wrote {FRAMES} images" in result.output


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


def test_exporting_to_wasb_again_leaves_no_earlier_stretch(tmp_path: Path, monkeypatch):
    ws = _clip(tmp_path)
    _relabel(ws, {5: {"status": "draft"}})
    assert _export(tmp_path, monkeypatch, "--format", "wasb").exit_code == 0
    assert set(_stretches(ws.export_dir / "wasb")) == {0, 6}
    _relabel(ws, {n: {"status": "draft"} for n in range(5, FRAMES)})
    labels, frames = _files(ws.labels_dir), _files(ws.frames_dir)

    assert _export(tmp_path, monkeypatch, "--format", "wasb").exit_code == 0
    names = {f"{n:06d}.jpg" for n in range(5)} | {"Label.csv"}
    assert set(_files(ws.export_dir)) == {f"wasb/clip1/000000/{name}" for name in names}
    assert [p.name for p in (ws.export_dir / "wasb" / "clip1").iterdir()] == ["000000"]
    assert (_files(ws.labels_dir), _files(ws.frames_dir)) == (labels, frames)


@both_formats
@pytest.mark.parametrize("where", ["copying", "swapping"])
def test_an_interrupted_export_leaves_the_earlier_one(tmp_path: Path, monkeypatch, where: str, format: str):
    from scout_amador.core.config import load_config
    from scout_amador.pipeline import export

    ws = _clip(tmp_path)
    assert _export(tmp_path, monkeypatch, "--format", format).exit_code == 0
    before = _files(ws.export_dir)
    _relabel(ws, {5: {"status": "draft"}})

    copy, rename = shutil.copyfile, Path.rename

    def stop_copying(src, dst):
        if Path(src).name == "7.jpg":
            raise KeyboardInterrupt
        return copy(src, dst)

    def stop_swapping(self, target):
        if self.name == f"{format}.new":
            raise KeyboardInterrupt
        return rename(self, target)

    with monkeypatch.context() as m, pytest.raises(KeyboardInterrupt):
        if where == "copying":
            m.setattr(export.shutil, "copyfile", stop_copying)
        else:
            m.setattr(Path, "rename", stop_swapping)
        if format == "coco":
            export.export_coco(ws, load_config().export, ws.export_dir / "coco", lambda _: None)
        else:
            export.export_wasb(ws, ws.export_dir / "wasb", lambda _: None)
    assert _files(ws.export_dir) == before

    # What a killed run leaves behind doesn't get into the next export.
    left_behind = ws.export_dir / f"{format}.new"
    left_behind.mkdir()
    (left_behind / "stray.jpg").write_bytes(b"")
    assert _export(tmp_path, monkeypatch, "--format", format).exit_code == 0
    tables = 1 if format == "coco" else 2  # one JSON, or a Label.csv for each side of frame 5
    assert len(_files(ws.export_dir)) == FRAMES - 1 + tables
