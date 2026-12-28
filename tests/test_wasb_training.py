"""WASB trained from a labelled set (T305): `training-set --format wasb`, `train` and `bench`.

The made-up games and clips are those of test_training.py, and the commands are run as the CLI runs them.
Sets are read back with WASB's own reader.
"""

import csv
import hashlib
import json
import math
import os
import shlex
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
import torch
from test_training import CLIPS, HEIGHT, POS, TRAIN_A, TRAIN_B, TRAIN_CLIPS, _clip, _files, _invoke, _registry
from torch.utils.data import DataLoader
from wasb_reader import open_export

from scout_amador.core.config import load_config
from scout_amador.core.errors import ScoutError
from scout_amador.detection import wasb, wasb_training
from scout_amador.detection.wasb_net import WasbNet
from scout_amador.detection.wasb_training import Sample, heat_loss, train_wasb, wanted_heat
from scout_amador.labels.export import Stretch, read_wasb_table, wasb_table
from scout_amador.labels.store import LabelStore
from scout_amador.labels.windows import choose_windows
from scout_amador.pipeline import bench
from scout_amador.storage.workspace import Workspace

WINDOW = 512


def test_wasb_training_set_trains_weights_that_bench_loads(tmp_path: Path, monkeypatch):
    """The real commands, with WasbNet on the CPU, one epoch and few samples. It checks files, not quality."""
    for clip_id, game in CLIPS.items():
        _clip(tmp_path, clip_id, game)
    _registry(tmp_path)
    settings = tmp_path / "training.yaml"
    settings.write_text(
        json.dumps(
            {
                "training": {"check_games": 1, "every": 6, "workers": 0},
                "wasb_training": {"epochs": 1, "batch_size": 2},
                "detect": {"device": "cpu"},
            }
        )
    )
    config = ["--config", str(settings)]

    made = _invoke(tmp_path, monkeypatch, "training-set", "--format", "wasb", *config)
    assert made.exit_code == 0, made.output
    dataset = tmp_path / "training" / "ball-wasb"
    assert (dataset / "train").is_dir() and (dataset / "valid").is_dir()

    out = tmp_path / "models" / "wasb-try"
    trained = _invoke(tmp_path, monkeypatch, "train", str(dataset), str(out), *config)
    assert trained.exit_code == 0, trained.output
    for name in ("weights.pth", "metrics.csv", "training.json"):
        assert (out / name).stat().st_size, name
    record = json.loads((out / "training.json").read_text())

    spec = f"wasb@{WINDOW}:{out / 'weights.pth'}"
    clip = f"{TRAIN_A}-1"
    benched = _invoke(tmp_path, monkeypatch, "bench", clip, "--model", spec, *config)
    assert benched.exit_code == 0, f"{benched.output} {benched.exception!r}"
    results = json.loads((Workspace(tmp_path, clip).benchmark_dir / "results.json").read_text())
    assert results[spec]["detector"]["model"] == "wasb"
    assert results[spec]["detector"]["weights_sha256"] == record["weights_sha256"]


NOTEBOOK = Path(__file__).parents[1] / "notebooks" / "train_wasb.ipynb"


def _settings(root: Path, wasb_training: dict | None = None, **training) -> Path:
    path = root / "wasb.yaml"
    content = {
        "training": {"check_games": 1, "workers": 0, **training},
        "wasb_training": {"epochs": 1, "batch_size": 2, **(wasb_training or {})},
        "detect": {"device": "cpu"},
    }
    path.write_text(json.dumps(content))
    return path


def _make_set(root: Path, monkeypatch, wasb_training: dict | None = None, **training):
    config = _settings(root, wasb_training, **training)
    return _invoke(root, monkeypatch, "training-set", "--format", "wasb", "--config", str(config))


def _two_games(root: Path) -> None:
    for game in (TRAIN_A, TRAIN_B):
        _clip(root, f"{game}-1", game)
    _registry(root)


def _small_set(root: Path, monkeypatch, **training) -> Path:
    """A set from two made-up train games, one on each side."""
    _two_games(root)
    made = _make_set(root, monkeypatch, **training)
    assert made.exit_code == 0, f"{made.output} {made.exception!r}"
    return root / "training" / "ball-wasb"


def _change_labels(ws: Workspace, change) -> None:
    """Save the made-up labels again, each as `change(frame, row)` gives it. None leaves a frame out."""
    rows = [
        {"frame": n, "time_s": n / 10, "x": x, "y": y, "visibility": "visible"}
        | {"status": "confirmed", "source": "manual"}
        for n, (x, y) in POS.items()
    ]
    LabelStore(ws.labels_dir).save_labels([r for r in (change(row["frame"], row) for row in rows) if r])


# The set


def test_both_sets_have_the_same_clips_on_each_side_and_wasbs_reader_opens_them(tmp_path: Path, monkeypatch):
    for clip_id, game in CLIPS.items():
        _clip(tmp_path, clip_id, game)
    _registry(tmp_path)
    assert _make_set(tmp_path, monkeypatch).exit_code == 0
    made = _invoke(tmp_path, monkeypatch, "training-set", "--config", str(_settings(tmp_path)))
    assert made.exit_code == 0

    folder = tmp_path / "training"
    ball, ball_wasb = (json.loads((folder / n / "set.json").read_text()) for n in ("ball", "ball-wasb"))
    assert "format" not in ball and ball_wasb["format"] == "wasb"
    seen = []
    for side in ("train", "valid"):
        for key in ("games", "clips"):
            assert ball["sides"][side][key] == ball_wasb["sides"][side][key]
        clips = sorted(p.name for p in (folder / "ball-wasb" / side).iterdir())
        assert clips == ball_wasb["sides"][side]["clips"]
        seen += clips
        samples = sum(len(open_export(folder / "ball-wasb" / side, clip).train) for clip in clips)
        assert samples == ball_wasb["sides"][side]["samples"] > 0
    assert sorted(seen) == sorted(TRAIN_CLIPS)


def test_each_image_has_its_own_ball_where_the_dot_is(tmp_path: Path, monkeypatch):
    folder = _small_set(tmp_path, monkeypatch, every=1, crops=6)
    size = (64, round(512 * HEIGHT / 1080), 3)
    seen = {True: 0, False: 0}
    for side in ("train", "valid"):
        (clip,) = (folder / side).iterdir()
        for window in open_export(folder / side, clip.name).train:
            for path, anno in zip(window["frames"], window["annos"], strict=True):
                image, center = cv2.imread(path), anno["center"]
                assert image.shape == size
                bright = np.argwhere(image.max(axis=2) > 128)
                seen[center.is_visible] += 1
                if not center.is_visible:
                    assert len(bright) < 25, path  # at most a piece, with the centre outside
                elif 4 < center.x < size[1] - 5 and 4 < center.y < size[0] - 5:
                    assert bright.mean(axis=0)[::-1] == pytest.approx((center.x, center.y), abs=0.6), path
            if Path(window["frames"][0]).parent.name.endswith("-0"):
                assert window["annos"][1]["center"].is_visible
    assert min(seen.values()) > 10


def test_the_same_labels_and_settings_give_the_same_set(tmp_path: Path, monkeypatch):
    folder = _small_set(tmp_path, monkeypatch)
    before = _files(folder)
    assert _make_set(tmp_path, monkeypatch).exit_code == 0
    assert _files(folder) == before
    settings = json.loads(before["set.json"])["settings"]
    assert settings == {"every": 3, "crops": 2, "check_games": 1, "seed": 0, "window_px": 512}
    assert _make_set(tmp_path, monkeypatch, seed=1).exit_code == 0
    assert _files(folder) != before


def _windows(
    stretches: list[Stretch], width: int = 1920, height: int = 1080, window_px: int = 512, **training
):
    return choose_windows(
        "clip", stretches, width, height, window_px, load_config({"training": training}).training
    )


def test_no_sample_crosses_a_gap():
    ball = (900.0, 500.0)
    found = _windows(
        [Stretch(0, [ball] * 5), Stretch(6, [ball] * 2), Stretch(9, [ball] * 4)], every=1, crops=1
    )
    assert [w.first for w in found] == [0, 1, 2, 9, 10]
    found = _windows([Stretch(1, [ball] * 11)], every=3, crops=2)
    assert [w.name for w in found] == [f"{n:06d}-{i}" for n in (3, 6, 9) for i in (0, 1)]


@pytest.mark.parametrize(
    "balls", [[None, (5.0, 1079.5), None], [(1919.9, 0.0), None, (3.0, 3.0)], [None, None, (700.0, 500.0)]]
)
def test_the_first_window_holds_the_ball_nearest_to_the_middle_frame(balls: list):
    nearest = next(i for i in (1, 0, 2) if balls[i])
    for seed in range(30):
        first, *_ = _windows([Stretch(0, balls)], seed=seed)
        assert 0 <= first.x <= 1920 - 512 and 0 <= first.y <= 1080 - 288
        x, y = first.balls[nearest]
        assert (first.x + x, first.y + y) == pytest.approx(balls[nearest])
        assert all(b is None for b, label in zip(first.balls, balls, strict=True) if label is None)


def test_a_ball_that_leaves_the_window_is_no_ball_there():
    (window,) = _windows([Stretch(0, [(100.0, 500.0), (105.0, 500.0), (1500.0, 500.0)])], crops=1)
    assert window.balls[0] and window.balls[1] and window.balls[2] is None


def test_windows_follow_the_height_of_the_frame_and_fit_in_it():
    (window,) = _windows([Stretch(0, [None] * 3)], width=2334, height=1160, crops=1)
    assert (window.width, window.height) == (550, 309)
    for width, height in ((1920, 1080), (608, 1080), (320, 240)):
        for w in _windows([Stretch(0, [None] * 3)], width, height, 1080, crops=20):
            assert w.x + w.width <= width and w.y + w.height <= height


def test_a_label_on_the_very_edge_of_the_image_does_not_stop_the_set():
    (window,) = _windows([Stretch(0, [(1920.0, 1080.0)] * 3)], crops=1)
    assert window.balls == [None] * 3


def test_a_table_is_read_back_as_written_and_a_wrong_one_is_refused():
    balls = [(1.25, 3.0), None, (0.0, 0.0)]
    assert read_wasb_table(wasb_table(balls)) == balls
    good = wasb_table(balls)
    for bad in (
        "",
        "a,b\n",
        good.replace("000001", "000007"),
        good.replace("1.25", "nan"),
        good.replace("1.25", "x"),
        good.replace(",1,", ",2,"),
    ):
        with pytest.raises(ValueError):
            read_wasb_table(bad)


def test_a_clip_without_three_frames_in_a_row_is_left_out_by_name(tmp_path: Path, monkeypatch):
    _two_games(tmp_path)
    gaps = _clip(tmp_path, f"{TRAIN_A}-2", TRAIN_A)
    _change_labels(gaps, lambda n, row: row if n % 3 != 1 else None)
    made = _make_set(tmp_path, monkeypatch)
    assert made.exit_code == 0
    assert f"left out {TRAIN_A}-2" in made.output
    sides = json.loads((tmp_path / "training/ball-wasb/set.json").read_text())["sides"]
    assert sorted(sides["train"]["clips"] + sides["valid"]["clips"]) == [f"{TRAIN_A}-1", f"{TRAIN_B}-1"]


# Refusals


@pytest.mark.parametrize("case", ["no registry", "one game", "no three in a row", "bad frame"])
def test_a_refused_set_leaves_the_earlier_one(tmp_path: Path, monkeypatch, case: str):
    _small_set(tmp_path, monkeypatch)
    ws = Workspace(tmp_path, f"{TRAIN_B}-1")
    if case == "no registry":
        (tmp_path / "registry.json").unlink()
    elif case == "one game":
        (ws.labels_dir / "ball.parquet").unlink()
    elif case == "no three in a row":
        _change_labels(ws, lambda n, row: row if n % 3 != 1 else None)
    else:
        (ws.frames_dir / "4.jpg").write_bytes(b"not an image")
    before = _files(tmp_path)
    made = _make_set(tmp_path, monkeypatch)
    message = {
        "no registry": "no game registry",
        "one game": "1 train games",
        "no three in a row": "3 reviewed frames in a row",
        "bad frame": "can't read the frame",
    }[case]
    assert isinstance(made.exception, ScoutError) and message in str(made.exception)
    assert _files(tmp_path) == before


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("image", "isn't complete"),
        ("table", "isn't complete"),
        ("sample", "isn't complete"),
        ("bad table", "isn't a folder that"),
        ("format", "unknown format 'other'"),
        ("window", "isn't a folder that"),
        ("out exists", "already exists"),
    ],
)
def test_a_refused_training_writes_nothing(tmp_path: Path, monkeypatch, case: str, message: str):
    dataset, out = _small_set(tmp_path, monkeypatch), tmp_path / "out"
    monkeypatch.setattr("scout_amador.pipeline.training.train_wasb", lambda *_: pytest.fail("it trained"))
    table = next((dataset / "valid").rglob("Label.csv"))
    record = json.loads((dataset / "set.json").read_text())
    if case == "image":
        (table.parent / "000001.jpg").unlink()
    elif case == "table":
        table.unlink()
    elif case == "sample":
        for path in table.parent.iterdir():
            path.unlink()
        table.parent.rmdir()
    elif case == "bad table":
        table.write_text("not a table")
    elif case == "format":
        (dataset / "set.json").write_text(json.dumps({**record, "format": "other"}))
    elif case == "window":
        (dataset / "set.json").write_text(json.dumps({**record, "settings": {}}))
    else:
        out.mkdir()
    before = _files(tmp_path)
    result = _invoke(
        tmp_path, monkeypatch, "train", str(dataset), str(out), "--config", str(tmp_path / "wasb.yaml")
    )
    assert isinstance(result.exception, ScoutError) and message in str(result.exception)
    assert _files(tmp_path) == before
    assert out.exists() == (case == "out exists")


# The training


@pytest.fixture
def small_input(monkeypatch):
    """The network's input made small, so that a test can train."""
    monkeypatch.setattr(wasb, "INPUT_WIDTH", 128)
    monkeypatch.setattr(wasb, "INPUT_HEIGHT", 72)


def _dots(folder: Path, count: int, seed: int, width: int = 128, height: int = 72) -> list[Sample]:
    """Samples of 3 images with a dot at another place in each. In every fourth, the second has none."""
    rng, samples = np.random.default_rng(seed), []
    folder.mkdir()
    for i in range(count):
        images, balls = [], []
        for n in range(3):
            ball = tuple(float(rng.integers(8, side - 8)) for side in (width, height))
            if i % 4 == 3 and n == 1:
                ball = None
            image = np.zeros((height, width, 3), np.uint8)
            if ball:
                cv2.circle(image, tuple(map(int, ball)), 3, (255, 255, 255), -1)
            images.append(folder / f"{i}-{n}.png")
            cv2.imwrite(str(images[-1]), image)
            balls.append(ball)
        samples.append(Sample(images, balls))
    return samples


def test_the_wanted_heat_read_as_the_benchmark_reads_it_gives_the_label(tmp_path: Path):
    (sample,) = _dots(tmp_path / "a", 1, seed=0, width=1024, height=576)
    x, wanted = wasb_training._Samples([sample], mirror=False)[0]
    assert x.shape == (9, 288, 512) and wanted.shape == (3, 288, 512)
    detector = wasb.Wasb.__new__(wasb.Wasb)
    detector._window = 1024  # the width of the image, which the input halves
    for i, (heat, ball) in enumerate(zip(wanted.numpy(), sample.balls, strict=True)):
        (found,) = detector._candidates(heat, 0, 0)
        assert found[:2] == pytest.approx(ball, abs=2)  # 1 px of the input
        assert found[2] == 1
        bright = np.argwhere(x[3 * i].numpy() > 1)
        assert bright.mean(axis=0)[::-1] * 2 == pytest.approx(ball, abs=2)


def test_the_wanted_heat_has_the_authors_shape_and_is_empty_without_a_ball():
    heat = wanted_heat((100.0, 50.0))
    assert heat[50, 100] == 1 and heat[50, 101] == 1
    assert heat[50, 102] == pytest.approx(0.6 * math.exp(1 - 4 / 6.25))
    assert heat[50, 103] == 0  # 0.6 * exp(1 - 9 / 6.25) is below 0.5
    assert not wanted_heat(None).any()


def test_the_colours_reach_the_network_as_scout_bench_gives_them(tmp_path: Path, small_input):
    paths = []
    for name, bgr in (("red", (0, 0, 255)), ("green", (0, 255, 0)), ("blue", (255, 0, 0))):
        image = np.zeros((72, 128, 3), np.uint8)
        image[30:40, 50:60] = bgr
        paths.append(tmp_path / f"{name}.png")
        cv2.imwrite(str(paths[-1]), image)
    x = wasb_training._Samples([Sample(paths, [None] * 3)], mirror=False)[0][0].numpy()
    # Red of the first image, green of the second and blue of the third.
    assert np.flatnonzero((x > 1).any(axis=(1, 2))).tolist() == [0, 4, 8]
    assert np.array_equal(x, wasb.network_input([bench._load(p) for p in paths], 0, 0, 128))


def test_a_mirrored_sample_has_its_ball_mirrored_too(tmp_path: Path, monkeypatch, small_input):
    (sample,) = _dots(tmp_path / "a", 1, seed=0)
    plain, plain_heat = wasb_training._Samples([sample], mirror=False)[0]
    monkeypatch.setattr(torch, "rand", lambda *_: torch.tensor(0.1))
    x, heat = wasb_training._Samples([sample], mirror=True)[0]
    assert torch.equal(x, plain.flip(-1)) and torch.equal(heat, plain_heat.flip(-1))
    monkeypatch.setattr(torch, "rand", lambda *_: torch.tensor(0.9))
    assert torch.equal(wasb_training._Samples([sample], mirror=True)[0][0], plain)


def test_the_loss_is_the_one_worked_out_by_hand():
    logits, wanted = torch.tensor([0.0, math.log(3)]), torch.tensor([1.0, 0.0])  # heats of 0.5 and 0.75
    by_hand = (0.5**2 * -math.log(0.5) + 0.75**2 * -math.log(0.25)) / 2
    assert heat_loss(logits, wanted).item() == pytest.approx(by_hand)


def _train(tmp_path: Path, learn: list[Sample], check: list[Sample], **settings) -> tuple[Path, list[str]]:
    out, said = tmp_path / "out", []
    out.mkdir()
    c = load_config({"wasb_training": settings}).wasb_training
    train_wasb(learn, check, out, c, 0, 0, "cpu", said.append)
    return out, said


def test_a_short_training_learns_where_the_ball_is(tmp_path: Path, small_input):
    """17 samples in batches of 4, so the last batch has one."""
    learn, check = _dots(tmp_path / "learn", 17, seed=1), _dots(tmp_path / "check", 4, seed=2)
    out, _ = _train(tmp_path, learn, check, epochs=8, batch_size=4, learning_rate=0.003)
    net = wasb._load(out / "weights.pth")
    right = 0
    for x, wanted in wasb_training._Samples(check, mirror=False):
        with torch.inference_mode():
            heats = net(x[None])[0].sigmoid().numpy()
        for heat, target in zip(heats, wanted.numpy(), strict=True):
            if target.any():
                right += target[np.unravel_index(heat.argmax(), heat.shape)] > 0
    assert right >= 10  # of 11 dots, each in its own frame's map


def test_the_check_changes_nothing_in_the_network(tmp_path: Path, small_input):
    net = WasbNet().train()  # as _learn leaves it
    before = {name: value.clone() for name, value in net.state_dict().items()}
    samples = wasb_training._Samples(_dots(tmp_path / "a", 2, seed=0), mirror=False)
    wasb_training._check(net, DataLoader(samples, 2), "cpu")
    assert [name for name, value in net.state_dict().items() if not torch.equal(value, before[name])] == []


def test_only_the_samples_to_learn_from_are_shuffled_and_mirrored(tmp_path: Path, monkeypatch, small_input):
    given = {}

    def keep(name: str, batches: DataLoader) -> float:
        given[name] = [pair for x, wanted in batches for pair in zip(x, wanted, strict=True)]
        return 0.5

    monkeypatch.setattr(wasb_training, "_learn", lambda net, batches, *_: keep("learn", batches))
    monkeypatch.setattr(wasb_training, "_check", lambda net, batches, *_: keep("check", batches))
    learn, check = _dots(tmp_path / "learn", 16, seed=1), _dots(tmp_path / "check", 16, seed=2)
    _train(tmp_path, learn, check, epochs=1, batch_size=4)

    def matched(name: str, samples: list[Sample]) -> list[tuple[int, bool]]:
        """For each sample given, its number in `samples` and whether it is mirrored."""
        plain = list(wasb_training._Samples(samples, mirror=False))
        found = []
        for x, wanted in given[name]:
            (match,) = [
                (i, mirrored)
                for i, (a, b) in enumerate(plain)
                for mirrored in (False, True)
                if torch.equal(x, a.flip(-1) if mirrored else a)
                and torch.equal(wanted, b.flip(-1) if mirrored else b)
            ]
            found.append(match)
        return found

    order, mirrored = zip(*matched("learn", learn), strict=True)
    assert sorted(order) == list(range(16)) and list(order) != sorted(order)
    assert set(mirrored) == {False, True}
    assert matched("check", check) == [(i, False) for i in range(16)]


def _scripted(monkeypatch, losses: list[float]) -> None:
    """Each epoch puts its number in one weight, and has this loss on valid/."""
    epochs = iter(range(1, len(losses) + 1))
    script = iter(losses)

    def learn(net, *_):
        torch.nn.init.constant_(net.final_layers[0].bias, next(epochs))
        return 0.5

    monkeypatch.setattr(wasb_training, "_learn", learn)
    monkeypatch.setattr(wasb_training, "_check", lambda *_: next(script))


def test_the_weights_kept_are_those_of_the_lowest_loss(tmp_path: Path, monkeypatch, small_input):
    _scripted(monkeypatch, [0.9, math.nan, 0.2, 0.4, 0.2, 0.3])
    sample = _dots(tmp_path / "a", 1, seed=0)
    out, said = _train(tmp_path, sample, sample, epochs=6)
    assert wasb._load(out / "weights.pth").final_layers[0].bias.tolist() == [3, 3, 3]
    rows = list(csv.DictReader((out / "metrics.csv").open()))
    assert [float(r["learning_rate"]) for r in rows] == pytest.approx([1e-3, 1e-3, 1e-4, 1e-4, 1e-5, 1e-5])
    assert [r["valid_loss"] for r in rows] == ["0.9", "nan", "0.2", "0.4", "0.2", "0.3"]
    assert [line.endswith("the best so far") for line in said] == [True, False, True, False, False, False]


def test_a_loss_that_is_never_a_number_gives_no_weights(tmp_path: Path, monkeypatch, small_input):
    _scripted(monkeypatch, [math.nan, math.nan])
    sample = _dots(tmp_path / "a", 1, seed=0)
    with pytest.raises(ScoutError, match="never a number"):
        _train(tmp_path, sample, sample, epochs=2)
    assert not (tmp_path / "out" / "weights.pth").exists()


def test_it_learns_from_train_and_checks_with_valid(tmp_path: Path, monkeypatch):
    dataset, given = _small_set(tmp_path, monkeypatch), {}

    def keep(learn, check, out, *_):
        given.update(train=learn, valid=check)
        (out / "weights.pth").touch()

    monkeypatch.setattr("scout_amador.pipeline.training.train_wasb", keep)
    config = str(tmp_path / "wasb.yaml")
    result = _invoke(tmp_path, monkeypatch, "train", str(dataset), str(tmp_path / "out"), "--config", config)
    assert result.exit_code == 0, f"{result.output} {result.exception!r}"
    for side in ("train", "valid"):
        images = sorted(path for sample in given[side] for path in sample.images)
        assert images == sorted((dataset / side).rglob("*.jpg")) != []


def test_a_training_needs_no_training_packages_and_records_its_settings(
    tmp_path: Path, monkeypatch, small_input
):
    from scout_amador.detection import training

    monkeypatch.setattr(training, "find_spec", lambda _: None)
    _two_games(tmp_path)
    assert _make_set(tmp_path, monkeypatch, {"window_px": 900}, every=12, crops=1).exit_code == 0
    # The windows of the set count, not those of the settings at the training.
    config = str(_settings(tmp_path, {"window_px": 300}))
    dataset, out = tmp_path / "training" / "ball-wasb", tmp_path / "out"
    result = _invoke(tmp_path, monkeypatch, "train", str(dataset), str(out), "--config", config)
    assert result.exit_code == 0, f"{result.output} {result.exception!r}"
    assert f"--model wasb@900:{out / 'weights.pth'}" in result.output
    record = json.loads((out / "training.json").read_text())
    assert record["model"] == "wasb"
    assert record["settings"] == {
        "epochs": 1, "batch_size": 2, "learning_rate": 0.001, "workers": 0, "seed": 0
    }  # fmt: skip
    assert record["set"] == json.loads((dataset / "set.json").read_text())
    assert record["weights_sha256"] == hashlib.sha256((out / "weights.pth").read_bytes()).hexdigest()


# The notebook


def _code() -> list[str]:
    cells = [c for c in json.loads(NOTEBOOK.read_text())["cells"] if c["cell_type"] == "code"]
    assert cells and all(c["outputs"] == [] and c["execution_count"] is None for c in cells)
    return [line for c in cells for line in "".join(c["source"]).splitlines()]


def test_the_notebook_installs_from_the_lockfile_and_stays_in_the_session():
    code = "\n".join(_code())
    (install,) = [line for line in _code() if "uv sync" in line]
    assert "--frozen" in shlex.split(install)
    for way_out in ("drive", "http", "curl", "scp", "gsutil", "wandb", "huggingface"):
        assert way_out not in code.lower()
    assert code.count("/content/wasb-ball") == 1  # the output folder is named once
    assert 'files.download(f"{OUT}/{name}")' in code


def test_the_notebooks_own_line_trains(tmp_path: Path, monkeypatch):
    """In a new process, with the plotting backend that Colab's kernel sets. One sample on each side."""
    dataset, out = _small_set(tmp_path, monkeypatch, every=12, crops=1), tmp_path / "models" / "try"
    (line,) = [line for line in _code() if "scout train" in line]
    bin_dir = tmp_path / "scout" / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "scout").symlink_to(Path(sys.executable).parent / "scout")
    for colab, here in (
        ("/content/scout", tmp_path / "scout"),
        ("/content/ball-wasb", dataset),
        ("{OUT}", out),
    ):
        assert line.count(colab) == 1, line
        line = line.replace(colab, shlex.quote(str(here)))
    command = f"{line.removeprefix('!')} --config {shlex.quote(str(tmp_path / 'wasb.yaml'))}"
    env = {**os.environ, "MPLBACKEND": "module://matplotlib_inline.backend_inline"}
    result = subprocess.run(["bash", "-c", command], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert {p.name for p in out.iterdir()} == {"weights.pth", "metrics.csv", "training.json"}
