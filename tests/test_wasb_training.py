"""WASB trained from a labelled set (T305): `training-set --format wasb`, `train` and `bench`.

The made-up games and clips are those of test_training.py, and the commands are run as the CLI runs them.
Tests of the windows, the loss and the refusals come with the implementation.
"""

import json
from pathlib import Path

from test_training import CLIPS, TRAIN_A, _clip, _invoke, _registry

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
