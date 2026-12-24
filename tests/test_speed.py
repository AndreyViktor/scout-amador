"""`scout speed <game>`: one table with a row per measurement, with a fake detector and a small video."""

import numpy as np
import polars as pl
from typer.testing import CliRunner

from scout_amador.cli.main import app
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
