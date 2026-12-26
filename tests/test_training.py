"""`scout training-set` and the detector's reading of trained weights (T301).

The set is read back with supervision, as in test_export.py. The clips of a side are found by the start of
their image names, which is the clip's id and a dash, as `scout export` names them.
"""

import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.labels.store import LabelMeta, LabelStore
from scout_amador.storage.games import RegisteredGame, Registry
from scout_amador.storage.workspace import CutFrom, GameInfo, SourceFile, Workspace

FRAMES = 12
WIDTH, HEIGHT = 320, 240
POS = {n: (20.0 + 10 * n, 30.0 + 5 * n) for n in range(FRAMES)}
# Made-up games, one of each place. Their dates say nothing about the real split.
TRAIN_A, TRAIN_B, TRAIN_C = "2027-01-04", "2027-01-06", "2027-01-08"
TUNE, HOLDOUT = "2027-01-05", "2027-01-11"
# Each clip with the game it is cut from. None: a clip outside the split, as clip01 is.
CLIPS = {
    f"{TRAIN_A}-1": TRAIN_A,
    f"{TRAIN_A}-2": TRAIN_A,  # the second clip of a train game
    f"{TRAIN_B}-1": TRAIN_B,
    f"{TRAIN_C}-1": TRAIN_C,
    f"{TUNE}-1": TUNE,
    f"{HOLDOUT}-1": HOLDOUT,
    "clip01": None,
}
TRAIN_CLIPS = {clip for clip, game in CLIPS.items() if game in (TRAIN_A, TRAIN_B, TRAIN_C)}


def _clip(root: Path, clip_id: str, cut_from: str | None) -> Workspace:
    """As `_clip` in test_export.py, with the clip's id and its game as arguments."""
    ws = Workspace(root, clip_id)
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint=f"fp-{clip_id}")
    cut = CutFrom(game=cut_from, start_s=0.0) if cut_from else None
    ws.create(
        GameInfo(id=clip_id, kind="clip", fps=10.0, width=WIDTH, height=HEIGHT, files=[source], cut_from=cut)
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


def _registry(root: Path) -> None:
    places = [
        (TRAIN_A, "train"),
        (TRAIN_B, "train"),
        (TRAIN_C, "train"),
        (TUNE, "tune"),
        (HOLDOUT, "holdout"),
    ]
    Registry(games=[RegisteredGame(id=game, place=place, files=[]) for game, place in places]).save(root)


def _clips_in(folder: Path) -> set[str]:
    """The clips that have an image in the folder, from the names of its images."""
    import supervision as sv

    dataset = sv.DetectionDataset.from_coco(str(folder), str(folder / "_annotations.coco.json"))
    names = [Path(p).name for p in dataset.annotations]
    return {clip for clip in CLIPS if any(name.startswith(f"{clip}-") for name in names)}


def test_training_set_puts_each_train_game_on_one_side_and_no_other_clip_in_it(tmp_path: Path, monkeypatch):
    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    for clip_id, game in CLIPS.items():
        _clip(tmp_path, clip_id, game)
    _registry(tmp_path)
    settings = tmp_path / "training.yaml"
    settings.write_text("training: {check_games: 1}\n")  # one check game, so the sides can be told apart

    result = CliRunner().invoke(app, ["training-set", "--config", str(settings)])
    assert result.exit_code == 0, " ".join(result.output.split())

    root = tmp_path / "training" / "ball"
    train, valid = _clips_in(root / "train"), _clips_in(root / "valid")
    assert not train & valid
    assert train | valid == TRAIN_CLIPS  # tune, holdout and clip01 are nowhere

    games = {"train": {CLIPS[c] for c in train}, "valid": {CLIPS[c] for c in valid}}
    assert not games["train"] & games["valid"]  # a game is on one side only
    assert len(games["valid"]) == 1  # the check games: the one that check_games asks for
    for game in (TRAIN_A, TRAIN_B, TRAIN_C):
        clips = {c for c, g in CLIPS.items() if g == game}
        assert clips <= train or clips <= valid, f"the clips of {game} are on both sides"


def test_weights_with_only_a_ball_class_find_the_ball_and_no_person(tmp_path: Path, monkeypatch):
    import rfdetr

    from scout_amador.detection.rfdetr import RfdetrDetector

    class BallOnlyModel:
        """Trained on one class: 0 is the ball. 1 is rfdetr's background, and must not be a person."""

        class_names = ("ball",)

        def predict(self, images, threshold, include_source_image, **_):
            return SimpleNamespace(
                xyxy=np.array([[10.0, 10.0, 20.0, 20.0], [100.0, 100.0, 120.0, 120.0]]),
                confidence=np.array([0.9, 0.8]),
                class_id=np.array([0, 1]),
            )

    model = BallOnlyModel()
    weights = tmp_path / "weights.pth"
    weights.write_bytes(b"")
    monkeypatch.setattr(rfdetr, "RFDETRSmall", lambda **_: model)
    monkeypatch.setattr(rfdetr.RFDETR, "from_checkpoint", staticmethod(lambda *_, **__: model))

    found = RfdetrDetector("small", None, weights, "cpu")(np.zeros((HEIGHT, WIDTH, 3), np.uint8))
    assert found.is_ball.tolist() == [True, False]
    assert not found.is_person.any()


NOTEBOOK = Path(__file__).parents[1] / "notebooks" / "train_rfdetr.ipynb"


def _invoke(root: Path, monkeypatch, *args: str):
    from scout_amador.cli.main import app

    monkeypatch.setenv("SCOUT_DATA", str(root))
    return CliRunner().invoke(app, list(args))


def _settings(root: Path, **training) -> Path:
    path = root / "training.yaml"
    path.write_text(json.dumps({"training": {"check_games": 1, **training}, "detect": {"device": "cpu"}}))
    return path


def _files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def _small_set(root: Path, monkeypatch, **training) -> Path:
    """A set from two made-up train games, one on each side."""
    for game in (TRAIN_A, TRAIN_B):
        _clip(root, f"{game}-1", game)
    _registry(root)
    result = _invoke(root, monkeypatch, "training-set", "--config", str(_settings(root, **training)))
    assert result.exit_code == 0, result.output
    return root / "training" / "ball"


def _crops(folder: Path) -> list[tuple[str, np.ndarray, list[list[float]]]]:
    """Each image of a side, by name, with its COCO boxes."""
    content = json.loads((folder / "_annotations.coco.json").read_text())
    return [
        (
            i["file_name"],
            cv2.imread(str(folder / i["file_name"])),
            [a["bbox"] for a in content["annotations"] if a["image_id"] == i["id"]],
        )
        for i in content["images"]
    ]


def test_each_crop_holds_the_whole_ball_in_the_middle_of_its_box_or_none_of_it(tmp_path: Path, monkeypatch):
    folder = _small_set(tmp_path, monkeypatch, every=1, crops=8)

    side_px = round(640 * HEIGHT / 1080)
    seen = {True: 0, False: 0}
    for side in ("train", "valid"):
        for name, image, boxes in _crops(folder / side):
            assert image.shape == (side_px, side_px, 3)
            bright = np.argwhere(image.max(axis=2) > 128)
            seen[bool(boxes)] += 1
            if not boxes:
                assert not len(bright), name
                continue
            x, y, w, h = boxes[0]
            assert w == h == pytest.approx(16 * HEIGHT / 1080)
            assert len(bright) >= 25, name  # the dot of radius 3 isn't cut
            assert bright.mean(axis=0)[::-1] == pytest.approx((x + w / 2, y + h / 2), abs=0.6), name
    assert min(seen.values()) > 10

    first = [boxes for name, _, boxes in _crops(folder / "train") if name.endswith("-0.jpg")]
    assert len(first) == FRAMES and all(first)  # the first crop of a frame has its ball


def test_the_same_labels_and_settings_give_the_same_set(tmp_path: Path, monkeypatch):
    folder = _small_set(tmp_path, monkeypatch)
    before = _files(folder)
    assert (
        _invoke(tmp_path, monkeypatch, "training-set", "--config", str(tmp_path / "training.yaml")).exit_code
        == 0
    )
    assert _files(folder) == before

    record = json.loads(before["set.json"])
    assert record["settings"] == {
        "every": 3, "crop_px": 640, "crops": 2, "check_games": 1, "seed": 0, "ball_box_px": 16.0
    }  # fmt: skip
    for side in ("train", "valid"):
        assert record["sides"][side]["images"] == 2 * FRAMES / 3
        assert record["sides"][side]["clips"] == [f"{g}-1" for g in record["sides"][side]["games"]]

    other = _settings(tmp_path, seed=1)
    assert _invoke(tmp_path, monkeypatch, "training-set", "--config", str(other)).exit_code == 0
    assert _files(folder)["train/_annotations.coco.json"] != before["train/_annotations.coco.json"]


def _coco(tmp_path: Path, **row):
    from scout_amador.labels.export import to_coco

    ws = _clip(tmp_path, f"{TRAIN_A}-1", None)
    store = LabelStore(ws.labels_dir)
    base = {"frame": 0, "time_s": 0.0, "x": 1.0, "y": 238.5, "visibility": "visible"}
    store.save_labels([{**base, "status": "confirmed", "source": "manual", **row}])
    return to_coco(ws.id, store.labels(), store.meta(), 16)


def test_a_ball_at_the_edge_of_the_image_keeps_its_centre(tmp_path: Path):
    from scout_amador.labels.crops import choose_crops

    c = load_config({"training": {"crops": 200}}).training
    crops = choose_crops("clip", _coco(tmp_path), c)
    assert crops[0].ball
    with_ball = [k for k in crops if k.ball]
    assert len(with_ball) < len(crops)
    for k in with_ball:
        assert (k.x, k.y + k.side) == (0, HEIGHT)  # only the corner holds it
        assert k.ball[0] + k.ball[2] / 2 == pytest.approx(1.0)
        assert k.ball[1] + k.ball[3] / 2 == pytest.approx(238.5 - k.y)


def test_a_frame_without_a_ball_gives_crops_without_a_box_and_an_unreviewed_one_gives_none(tmp_path: Path):
    from scout_amador.labels.crops import choose_crops

    c = load_config().training
    hidden = choose_crops("clip", _coco(tmp_path / "a", visibility="hidden"), c)
    assert [k.ball for k in hidden] == [None] * c.crops
    assert choose_crops("clip", _coco(tmp_path / "b", status="draft"), c) == []


def test_a_crop_too_small_for_a_ball_is_refused(tmp_path: Path):
    from scout_amador.labels.crops import choose_crops

    with pytest.raises(ScoutError, match="crop_px is 20"):
        choose_crops(
            "clip", _coco(tmp_path, x=100.0, y=100.0), load_config({"training": {"crop_px": 20}}).training
        )


def test_a_refused_training_set_writes_nothing(tmp_path: Path, monkeypatch):
    for clip in (f"{TRAIN_A}-1", f"{TUNE}-1", "clip01"):
        _clip(tmp_path, clip, CLIPS[clip])
    settings = _settings(tmp_path)
    before = _files(tmp_path)
    result = _invoke(tmp_path, monkeypatch, "training-set", "--config", str(settings))
    assert isinstance(result.exception, ScoutError) and "no game registry" in str(result.exception)
    assert _files(tmp_path) == before

    _registry(tmp_path)
    before = _files(tmp_path)
    result = _invoke(tmp_path, monkeypatch, "training-set", "--config", str(settings))
    # The tune clip and clip01 don't count, so there is one game, and it would only check.
    assert isinstance(result.exception, ScoutError) and "1 train games" in str(result.exception)
    assert _files(tmp_path) == before
    assert not (tmp_path / "training").exists()


def test_a_frame_that_cannot_be_read_leaves_the_earlier_set(tmp_path: Path, monkeypatch):
    folder = _small_set(tmp_path, monkeypatch)
    before = _files(tmp_path / "training")
    (Workspace(tmp_path, f"{TRAIN_B}-1").frames_dir / "3.jpg").write_bytes(b"not an image")
    result = _invoke(tmp_path, monkeypatch, "training-set", "--config", str(tmp_path / "training.yaml"))
    assert isinstance(result.exception, ScoutError) and "can't read the frame" in str(result.exception)
    assert _files(tmp_path / "training") == before
    assert folder.is_dir()


@pytest.mark.parametrize("case", ["not a set", "incomplete", "out exists", "no packages"])
def test_a_refused_training_writes_nothing(tmp_path: Path, monkeypatch, case: str):
    from scout_amador.detection import training

    dataset, out = _small_set(tmp_path, monkeypatch), tmp_path / "out"
    monkeypatch.setattr(training, "find_spec", lambda _: None if case == "no packages" else object())
    monkeypatch.setattr("scout_amador.pipeline.training.train_rfdetr", lambda *_: pytest.fail("it trained"))
    if case == "not a set":
        (dataset / "set.json").unlink()
    elif case == "incomplete":
        next((dataset / "train").glob("*.jpg")).unlink()
    elif case == "out exists":
        out.mkdir()
        (out / "weights.pth").write_bytes(b"earlier")
    before = _files(tmp_path)

    result = _invoke(tmp_path, monkeypatch, "train", str(dataset), str(out))
    message = {
        "not a set": "isn't a folder that `scout training-set` wrote",
        "incomplete": "isn't complete",
        "out exists": "already exists",
        "no packages": "uv sync --group train",
    }[case]
    assert isinstance(result.exception, ScoutError) and message in str(result.exception)
    assert _files(tmp_path) == before
    assert out.exists() == (case == "out exists")


def _open_with(monkeypatch, tmp_path: Path, **model):
    """RfdetrDetector on a weights file that rfdetr opens as a model with these attributes."""
    import rfdetr

    from scout_amador.detection.rfdetr import RfdetrDetector

    fake = SimpleNamespace(**{"size": "rfdetr-small", **model})
    monkeypatch.setattr(rfdetr.RFDETR, "from_checkpoint", staticmethod(lambda *_, **__: fake))
    return RfdetrDetector("small", None, tmp_path / "weights.pth", "cpu")


def test_weights_of_another_size_or_without_a_ball_are_refused(tmp_path: Path, monkeypatch):
    with pytest.raises(ScoutError, match="rfdetr-nano, not of rfdetr-small"):
        _open_with(monkeypatch, tmp_path, size="rfdetr-nano", class_names=["ball"])
    with pytest.raises(ScoutError, match="no class 'ball', only: person, dog"):
        _open_with(monkeypatch, tmp_path, class_names=["person", "dog"])


def test_a_copy_of_the_stock_weights_keeps_the_stock_class_ids(tmp_path: Path, monkeypatch):
    from rfdetr.assets.coco_classes import COCO_CLASS_NAMES

    def predict(*_, **__):
        return SimpleNamespace(xyxy=np.zeros((3, 4)), confidence=np.ones(3), class_id=np.array([1, 37, 0]))

    detector = _open_with(monkeypatch, tmp_path, class_names=list(COCO_CLASS_NAMES), predict=predict)
    found = detector(np.zeros((HEIGHT, WIDTH, 3), np.uint8))
    assert found.is_person.tolist() == [True, False, False]
    assert found.is_ball.tolist() == [False, True, False]


def test_a_file_that_is_not_weights_is_refused(tmp_path: Path):
    from scout_amador.detection.rfdetr import RfdetrDetector

    path = tmp_path / "rf-detr-small.pth"
    path.write_bytes(b"not weights")
    with pytest.raises(ScoutError, match="can't open the weights"):
        RfdetrDetector("small", None, path, "cpu")


def _code_cells() -> list[dict]:
    return [c for c in json.loads(NOTEBOOK.read_text())["cells"] if c["cell_type"] == "code"]


def _notebook_line(command: str) -> str:
    lines = [line for c in _code_cells() for line in "".join(c["source"]).splitlines() if command in line]
    assert len(lines) == 1, lines
    return lines[0]


def test_the_notebook_has_no_outputs_installs_from_the_lockfile_and_stays_in_the_session():
    cells = _code_cells()
    assert cells
    assert all(c["outputs"] == [] and c["execution_count"] is None for c in cells)
    install = shlex.split(_notebook_line("uv sync"))
    assert "--frozen" in install and install[install.index("--group") + 1] == "train"
    code = "\n".join("".join(c["source"]) for c in cells)
    for way_out in ("drive", "http", "curl", "scp", "gsutil", "wandb", "huggingface"):
        assert way_out not in code.lower()


def _run_as_colab(line: str, root: Path, dataset: Path, out: Path) -> subprocess.CompletedProcess[str]:
    """Run a whole `!` line of the notebook in a new process, with the matplotlib backend its kernel sets.

    That backend's package isn't in the project's environment, on Colab or here.
    """
    bin_dir = root / "scout" / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "scout").symlink_to(Path(sys.executable).parent / "scout")
    paths = {
        "/content/scout": root / "scout",
        "/content/ball": dataset,
        "/content/rfdetr-small-ball": out,
    }
    for colab, here in paths.items():
        assert line.count(colab) == 1, line
        line = line.replace(colab, shlex.quote(str(here)))
    command = f"{line.removeprefix('!')} --config {shlex.quote(str(root / 'training.yaml'))}"
    env = {**os.environ, "SCOUT_DATA": str(root), "MPLBACKEND": "module://matplotlib_inline.backend_inline"}
    return subprocess.run(["bash", "-c", command], env=env, capture_output=True, text=True)


def test_the_notebooks_training_gives_weights_that_bench_loads(tmp_path: Path, monkeypatch):
    """The real rfdetr, for one epoch. So short a training finds no ball: only the files are checked."""
    from scout_amador.detection.rfdetr import STOCK_CACHE

    pytest.importorskip("pytorch_lightning", reason="the training packages aren't installed")
    if not (STOCK_CACHE / "rf-detr-small.pth").exists():
        pytest.skip("the stock weights aren't downloaded")
    small = {"resolution": 128, "epochs": 1, "batch_size": 2, "grad_accum_steps": 1, "workers": 0}
    dataset, out = _small_set(tmp_path, monkeypatch, **small), tmp_path / "models" / "try"

    result = _run_as_colab(_notebook_line("scout train"), tmp_path, dataset, out)
    assert result.returncode == 0, result.stdout + result.stderr

    weights = out / "weights.pth"
    record = json.loads((out / "training.json").read_text())
    assert record["weights_sha256"] == hashlib.sha256(weights.read_bytes()).hexdigest()
    assert record["settings"] == {**small, "seed": 0}
    assert record["set"] == json.loads((dataset / "set.json").read_text())
    assert record["setup"]["rfdetr"] and record["setup"]["device"].startswith("cpu")
    assert (out / "metrics.csv").stat().st_size

    spec = f"rfdetr-small@128:{weights}"
    clip = f"{TRAIN_A}-1"
    result = _invoke(
        tmp_path, monkeypatch, "bench", clip, "--model", spec, "--config", str(tmp_path / "training.yaml")
    )
    assert result.exit_code == 0, f"{result.output} {result.exception!r}"
    results = json.loads((Workspace(tmp_path, clip).benchmark_dir / "results.json").read_text())
    assert results[spec]["detector"]["weights_sha256"] == record["weights_sha256"]
    assert results[spec]["persons_per_frame"] == 0
