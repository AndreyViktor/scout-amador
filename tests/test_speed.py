"""`scout speed <game>`: one table with a row per measurement, with a fake detector and a small video."""

import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

from scout_amador.cli.main import app
from scout_amador.core.config import load_config
from scout_amador.detection.base import Detections
from scout_amador.pipeline.register import register


def _empty() -> Detections:
    return Detections(np.zeros((0, 4)), np.zeros(0), np.zeros(0, bool), np.zeros(0, bool))


class FakeDetector:
    """Finds nothing, and refuses TensorRT the way a machine without an NVIDIA GPU does."""

    def __call__(self, rgb):
        return _empty()

    def batch(self, images, half=False):
        return [_empty() for _ in images]

    def tensorrt(self, batch, height, width):
        from scout_amador.detection.base import Unsupported

        raise Unsupported("TensorRT needs an NVIDIA GPU")

    def describe(self):
        return {"model": "fake"}


def test_speed_writes_one_row_per_measurement(tmp_path, video, monkeypatch):
    from scout_amador.pipeline import speed

    monkeypatch.setenv("SCOUT_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(speed, "make_detector", lambda *a: FakeDetector())
    ws = register(tmp_path / "data", "dot", video, "clip")
    config = tmp_path / "speed.yaml"
    config.write_text("speed:\n  seconds: 0.01\n  batches: [1, 2]\n")

    result = CliRunner().invoke(app, ["speed", "dot", "--config", str(config)])
    assert result.exit_code == 0, result.output
    assert "tensorrt" in result.output

    rows = pl.read_csv(ws.benchmark_dir / "speed.csv").rows(named=True)
    # The engine row is the real detect loop, so only its presence is fixed here.
    assert sum(r["measure"] == "engine" for r in rows) == 1
    kinds = {
        (r["measure"], r["runtime"], r["precision"], r["batch"]) for r in rows if r["measure"] != "engine"
    }
    assert kinds == {
        ("decode", None, None, None),
        ("detector", "pytorch", "full", 1),
        ("detector", "pytorch", "full", 2),
        ("detector", "pytorch", "half", 1),
        ("detector", "pytorch", "half", 2),
        ("detector", "tensorrt", "half", 2),
    }
    assert len(rows) == 7

    refused = next(r for r in rows if r["runtime"] == "tensorrt")
    assert refused["ms_per_frame"] is None
    assert "NVIDIA GPU" in refused["note"]


# Times. A sleep is never shorter than asked, so "at least" is safe on a slow machine.


class SlowDetector(FakeDetector):
    def __init__(self, each=0.0):
        self.each, self.sizes = each, []

    def __call__(self, rgb):
        time.sleep(self.each)
        return _empty()

    def batch(self, images, half=False):
        self.sizes.append((len(images), half))
        time.sleep(self.each)
        return super().batch(images, half)


@pytest.fixture
def measure(tmp_path, video, monkeypatch):
    """Run the measurements on the 25-frame video, and give the rows."""
    from scout_amador.pipeline import speed

    ws = register(tmp_path / "data", "dot", video, "clip")

    def run(detector, *settings, **values):
        monkeypatch.setattr(speed, "make_detector", lambda *a: detector)
        config = load_config({"speed": {"seconds": 0.01, "batches": [1], **values}}, *settings)
        return speed.run_speed(ws, config).rows(named=True)

    run.table = ws.benchmark_dir / "speed.csv"
    return run


def row(rows, measure):
    return next(r for r in rows if r["measure"] == measure)


@pytest.mark.parametrize(("reader_s", "detector_s"), [(0.02, 0.002), (0.002, 0.02)])
def test_the_wait_is_the_time_outside_the_detector(measure, monkeypatch, reader_s, detector_s):
    from scout_amador.pipeline import detect

    real = detect.read_frames

    def slow_reader(*args):
        for item in real(*args):
            time.sleep(reader_s)
            yield item

    monkeypatch.setattr(detect, "read_frames", slow_reader)
    engine = row(measure(SlowDetector(detector_s), seconds=0.2), "engine")
    assert engine["wait_ms"] >= 1000 * reader_s
    assert engine["ms_per_frame"] - engine["wait_ms"] >= 1000 * detector_s
    assert (engine["wait_ms"] > engine["ms_per_frame"] / 2) == (reader_s > detector_s)


def test_each_measurement_stops_after_the_batch_that_crosses_the_limit(measure):
    detector = SlowDetector(0.03)
    rows = measure(detector, seconds=0.05, batches=[4, 1, 4])
    assert row(rows, "engine")["frames"] in (1, 2)
    timed = [r for r in rows if r["measure"] == "detector" and r["runtime"] == "pytorch"]
    assert [(r["precision"], r["batch"]) for r in timed] == [
        ("full", 1),
        ("full", 4),
        ("half", 1),
        ("half", 4),
    ]
    for r in timed:
        assert r["frames"] in (r["batch"], 2 * r["batch"])
        assert r["ms_per_frame"] >= 30 / r["batch"]
        assert r["setup_s"] >= 0.03


def test_a_limit_shorter_than_one_batch_still_measures_one(measure):
    rows = measure(SlowDetector(0.01), seconds=1e-9)
    assert [r["frames"] for r in rows] == [1, 1, 1, 1, None]


def test_the_engine_row_ends_with_the_video(measure):
    rows = measure(FakeDetector(), seconds=1.0)
    assert (row(rows, "decode")["frames"], row(rows, "engine")["frames"]) == (25, 25)


def test_a_batch_larger_than_the_video_repeats_its_frames(measure):
    detector = SlowDetector()
    measure(detector, batches=[30], seconds=1e-9)
    assert set(detector.sizes) == {(30, False), (30, True)}


@pytest.mark.parametrize("motion", [True, False])
def test_skipped_frames_are_not_counted(measure, motion):
    rows = measure(FakeDetector(), {"detect": {"every": 5, "motion": {"enabled": motion}}}, seconds=1.0)
    assert (row(rows, "decode")["frames"], row(rows, "engine")["frames"]) == (5, 5)


def test_what_the_machine_cannot_do_is_a_note_and_the_rest_goes_on(measure):
    from scout_amador.detection.base import Unsupported

    class NoHalf(FakeDetector):
        def batch(self, images, half=False):
            if half:
                raise Unsupported("not enough memory")
            return super().batch(images)

        def tensorrt(self, batch, height, width):
            assert (batch, height, width) == (2, 240, 320)
            return lambda images: [_empty() for _ in images]

    rows = measure(NoHalf(), batches=[1, 2])
    for r in rows:
        assert (r["ms_per_frame"] is None) == (r["precision"] == "half" and r["runtime"] == "pytorch")
        assert (r["note"] is None) == (r["ms_per_frame"] is not None)
        assert r["device"]
    assert rows[-1]["frames"] >= 2


def test_a_crash_keeps_the_rows_measured_before_it(measure):
    class Crashes(FakeDetector):
        def tensorrt(self, batch, height, width):
            raise RuntimeError("the build broke")

    with pytest.raises(RuntimeError, match="the build broke"):
        measure(Crashes())
    assert pl.read_csv(measure.table)["measure"].to_list() == ["decode", "engine", "detector", "detector"]


# The RF-DETR adapter, with a fake rfdetr class.


class FakeModel:
    """Says in each score how it was called: the image's first pixel. Records the rest."""

    def __init__(self, device, **_):
        self.device, self.calls = device, []
        self.model_config = SimpleNamespace(pretrain_weights="none.pth")

    def predict(self, images, threshold, include_source_image, shape=None):
        import torch

        if isinstance(self.device, Exception):
            raise self.device
        self.calls.append((shape, threshold, torch.is_autocast_enabled(self.device)))
        found = [
            SimpleNamespace(
                xyxy=np.array([[1.0, 2, 3, 4]]),
                confidence=np.array([i[0, 0, 0] / 255]),
                class_id=np.array([37]),
            )
            for i in (images if isinstance(images, list) else [images])
        ]
        return found if isinstance(images, list) else found[0]


@pytest.fixture
def adapter(monkeypatch):
    import rfdetr

    from scout_amador.detection.rfdetr import RfdetrDetector

    monkeypatch.setattr(rfdetr, "RFDETRSmall", FakeModel)
    return lambda device: RfdetrDetector("small", 1280, None, device)


def images(*values):
    return [np.full((1080, 1920, 3), v, np.uint8) for v in values]


def test_a_batch_gives_one_result_per_image_in_order_at_the_engine_size(adapter):
    detector = adapter("cpu")
    found = detector.batch(images(51, 255))
    assert [d.score[0] for d in found] == [0.2, 1.0]
    assert all(d.is_ball.all() for d in found)
    assert detector._model.calls == [((704, 1280), 0.01, False)]


def test_half_precision_runs_under_autocast_only_when_asked_for(adapter):
    detector = adapter("mps")
    detector.batch(images(1), half=True)
    detector.batch(images(1))
    assert [autocast for *_, autocast in detector._model.calls] == [True, False]


def test_half_precision_on_the_cpu_is_refused(adapter):
    from scout_amador.detection.base import Unsupported

    with pytest.raises(Unsupported, match="CPU"):
        adapter("cpu").batch(images(1), half=True)


def test_only_running_out_of_memory_becomes_a_reason(adapter):
    import torch

    from scout_amador.detection.base import Unsupported

    detector = adapter("cpu")
    for error in (torch.OutOfMemoryError("CUDA"), RuntimeError("MPS backend out of memory")):
        detector._model.device = error
        with pytest.raises(Unsupported, match="not enough memory"):
            detector.batch(images(1))
    detector._model.device = RuntimeError("something else")
    with pytest.raises(RuntimeError, match="something else"):
        detector.batch(images(1))


def test_tensorrt_says_which_of_the_two_is_missing(adapter, monkeypatch):
    from scout_amador.detection import rfdetr as module
    from scout_amador.detection.base import Unsupported

    with pytest.raises(Unsupported, match="NVIDIA GPU"):
        adapter("cpu").tensorrt(8, 1080, 1920)
    monkeypatch.setattr(module, "find_spec", lambda name: None if name == "polygraphy" else name)
    with pytest.raises(Unsupported, match=r"\(polygraphy\): uv pip install \"rfdetr\[tensorrt\]=="):
        adapter("cuda").tensorrt(8, 1080, 1920)


def test_tensorrt_builds_and_runs_an_engine_of_the_engine_size(adapter, monkeypatch):
    import rfdetr

    from scout_amador.detection import rfdetr as module

    asked, loaded = {}, []

    def export(output_dir, **options):
        asked.update(options)
        path = Path(output_dir) / "model.trt"
        path.write_text("engine")
        return path

    class Engine:
        def __init__(self, path):
            loaded.append(path.read_text())

        def predict(self, images, threshold, include_source_image):
            return FakeModel("cpu").predict(images, threshold, include_source_image)

    monkeypatch.setattr(module, "find_spec", lambda name: name)
    monkeypatch.setattr(rfdetr, "RFDETRInference", Engine)
    detector = adapter("cuda")
    detector._model.export = export
    run = detector.tensorrt(2, 1080, 1920)
    assert loaded == ["engine"]
    wanted = {"format": "tensorrt", "fp16": True, "batch_size": 2, "shape": (704, 1280), "verbose": False}
    assert asked == wanted
    assert [d.score[0] for d in run(images(0, 255))] == [0.0, 1.0]


def test_the_roof_crop_applies_to_batches_and_tensorrt():
    from scout_amador.detection.base import CropTop

    seen = []

    def found(images):
        seen.extend(i.shape for i in images)
        return [Detections(np.array([[1, 2, 3, 4]]), np.ones(1), np.ones(1, bool), np.zeros(1, bool))] * 2

    class Inner(FakeDetector):
        def batch(self, images, half=False):
            assert half
            return found(images)

        def tensorrt(self, batch, height, width):
            assert (batch, height, width) == (2, 756, 1920)
            return found

    cropped = CropTop(Inner(), 0.3)
    for results in (cropped.batch(images(0, 0), half=True), cropped.tensorrt(2, 1080, 1920)(images(0, 0))):
        assert [d.xyxy.tolist() for d in results] == [[[1, 326, 3, 328]]] * 2
    assert seen == [(756, 1920, 3)] * 4


def test_the_real_model_runs_a_batch_in_half_precision_on_this_gpu():
    import torch

    from scout_amador.detection.registry import make_detector
    from scout_amador.detection.rfdetr import STOCK_CACHE

    if not (torch.cuda.is_available() or torch.backends.mps.is_available()):
        pytest.skip("no GPU here")
    if not (STOCK_CACHE / "rf-detr-small.pth").exists():
        pytest.skip("the stock weights aren't downloaded")
    detector = make_detector("rfdetr-small@1280")
    noise = np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), np.uint8)
    for half in (False, True):
        found = detector.batch([noise, *images(90)], half=half)
        assert len(found) == 2
        assert all(np.isfinite(d.xyxy).all() and np.isfinite(d.score).all() for d in found)
