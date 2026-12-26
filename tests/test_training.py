"""`scout training-set` and the detector's reading of trained weights (T301).

The set is read back with supervision, as in test_export.py. The clips of a side are found by the start of
their image names, which is the clip's id and a dash, as `scout export` names them.
"""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from typer.testing import CliRunner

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
