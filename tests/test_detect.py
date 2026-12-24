"""The detect stage and the full pipeline with a fake detector: chunks, resuming, and motion."""

import numpy as np
import pytest

from scout_amador.core.config import load_config
from scout_amador.detection.base import CropTop, Detections
from scout_amador.detection.registry import parse_spec
from scout_amador.pipeline import detect
from scout_amador.pipeline.dag import DEFAULT_STAGES
from scout_amador.pipeline.detect import windows
from scout_amador.pipeline.register import register
from scout_amador.pipeline.runner import latest_runs, run_pipeline
from scout_amador.pipeline.stage import read_table
from scout_amador.storage.workspace import Workspace

SETTINGS = {
    "detect": {
        "chunk_seconds": 1.0,
        "motion": {"min_area": 1, "min_side": 1, "max_area": 9999, "max_side": 99},
    }
}


class FakeDetector:
    """One person standing still, and a ball wherever the frame's brightness says."""

    seen = 0

    def __call__(self, rgb):
        FakeDetector.seen += 1
        n = round(rgb[10, 10].mean() / 10)
        x = 60 + 8 * n
        boxes = np.array([[100, 80, 130, 160], [x - 4, 116, x + 4, 124]], float)
        return Detections(boxes, np.array([0.9, 0.5]), np.array([True, False]), np.array([False, True]))

    def describe(self):
        return {"model": "fake"}


@pytest.fixture
def game(video, tmp_path, monkeypatch) -> Workspace:
    monkeypatch.setattr(detect, "make_detector", lambda *a: FakeDetector())
    FakeDetector.seen = 0
    return register(tmp_path / "data", "dot", video, "clip")


def run(game, **more):
    done = run_pipeline(DEFAULT_STAGES, game, load_config(SETTINGS, more))
    return [n for n, r in done.items() if not r.cached]


def tables(game):
    runs = latest_runs(game)
    names = {"detect": ["frames", "persons", "ball_candidates"], "players": ["tracklets"], "ball": ["ball"]}
    return {n: read_table(runs[s], n) for s, ns in names.items() for n in ns}


def test_windows_do_not_depend_on_where_chunks_begin(video):
    whole = list(windows(video, 0, 25, 2))
    parts = [w for a in range(0, 25, 10) for w in windows(video, a, min(a + 10, 25), 2)]
    assert [w[0] for w in whole] == list(range(25))
    for a, b in zip(whole, parts, strict=True):
        assert a[0] == b[0]
        for p, q in zip(a[1:], b[1:], strict=True):
            assert (p is None and q is None) or np.array_equal(p, q)
    assert [w[0] for w in whole if w[2] is None] == [0, 1]
    assert [w[0] for w in whole if w[4] is None] == [23, 24]


def test_motion_finds_the_moving_dot(game):
    run(game)
    moving = tables(game)["ball_candidates"].filter(source="motion")
    for frame in range(2, 23):
        xs = moving.filter(frame=frame)["x"].to_numpy()
        assert np.abs(xs - (60 + 8 * frame)).min() < 2, frame


def test_a_deleted_chunk_is_redone_alone_with_the_same_result(game):
    run(game)
    assert FakeDetector.seen == 25
    before = tables(game)
    (latest_runs(game)["detect"] / "persons" / "part-00001.parquet").unlink()
    assert run(game) == [s.name for s in DEFAULT_STAGES]
    assert FakeDetector.seen == 25 + 10
    for name, df in tables(game).items():
        assert df.equals(before[name]), name


def test_an_interrupted_run_resumes_at_the_first_missing_chunk(game, monkeypatch):
    real, calls = detect.detect_chunk, []

    def crash_on_the_third(video, start, *rest):
        calls.append(start)
        if len(calls) == 3:
            raise KeyboardInterrupt
        return real(video, start, *rest)

    monkeypatch.setattr(detect, "detect_chunk", crash_on_the_third)
    with pytest.raises(KeyboardInterrupt):
        run(game)
    run(game)
    assert calls == [0, 10, 20, 20]
    assert len(tables(game)["frames"]) == 25


def test_later_stages_do_not_need_the_video(game, video):
    run(game)
    video.unlink()
    redone = ["teams", "linking", "possession", "events", "review", "report"]
    assert run(game, teams={"min_votes": 9}) == redone


def test_crop_top_gives_full_frame_boxes():
    class Echo:
        def __call__(self, rgb):
            assert rgb.shape == (70, 200, 3)
            return Detections(np.array([[1.0, 2, 3, 4]]), np.ones(1), np.ones(1, bool), np.zeros(1, bool))

        def describe(self):
            return {}

    assert CropTop(Echo(), 0.3)(np.zeros((100, 200, 3), np.uint8)).xyxy.tolist() == [[1, 32, 3, 34]]


def test_model_specs(tmp_path):
    from scout_amador.core.errors import ScoutError
    from scout_amador.detection.rfdetr import input_shape

    weights = tmp_path / "best.pth"
    weights.touch()
    assert parse_spec("rfdetr-small@1280").long_side == 1280
    assert parse_spec(f"rfdetr-medium@960:{weights}").weights == weights
    for bad in ("yolo11m@1280", "rfdetr-huge", "rfdetr-small@", "rfdetr-small:none.pth"):
        with pytest.raises(ScoutError):
            parse_spec(bad)
    assert input_shape(2334, 1160, 1280) == (640, 1280)  # clip01, the parity benchmark
    assert input_shape(1920, 1080, 1280) == (704, 1280)
    assert input_shape(1920, 756, 1280) == (512, 1280)  # 1080p without the top 30%
