"""`scout bench <clip> --model <spec>`: the detector's score and the tracker's, on a labelled clip."""

import json
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import polars as pl
import pytest
from typer.testing import CliRunner

from scout_amador.cli.main import app
from scout_amador.core.errors import ScoutError
from scout_amador.detection.base import Detections
from scout_amador.labels.store import LabelMeta, LabelStore, Zone
from scout_amador.pipeline import bench
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FRAMES = 10
WIDTH, HEIGHT = 640, 360
HIT_PX = 20.0
# The ball moves 60 px a frame, so no spot is fixed: the static filter keeps every candidate.
TRUTH = {n: (40.0 + 60 * n, 100.0) for n in range(FRAMES)}
# Frame -> (x, y, score) of each candidate the detector gives.
CANDIDATES = {
    **{n: [(*TRUTH[n], 0.5)] for n in range(7)},  # 0-6: a hit
    7: [(TRUTH[7][0], 200.0, 0.5)],  # a miss, 100 px away
    8: [(*TRUTH[8], 0.05)],  # below ball.min_score (0.10), so the tracker has no ball here
    9: [(*TRUTH[9], 0.5)],  # the label on frame 9 is hidden, so this is a wrong ball
}


class FakeDetector:
    """Frame n has brightness 10 * n in its corner, and the candidates CANDIDATES[n] for it."""

    def __call__(self, rgb):
        n = round(rgb[10, 10].mean() / 10)
        found = CANDIDATES[n]
        boxes = np.array([[x - 2, y - 2, x + 2, y + 2] for x, y, _ in found], float)
        score = np.array([s for *_, s in found], float)
        return Detections(boxes, score, np.zeros(len(found), bool), np.ones(len(found), bool))

    def describe(self):
        return {"model": "fake"}


def _clip(root: Path, dots=()) -> Workspace:
    """A clip whose frames also show the dots given, as (frame, x, y, brightness)."""
    ws = Workspace(root, "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=10.0, width=WIDTH, height=HEIGHT, files=[source]))
    ws.frames_dir.mkdir()
    for n in range(FRAMES):
        image = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        image[:40, :40] = n * 10
        for _, x, y, brightness in (d for d in dots if d[0] == n):
            cv2.circle(image, (round(x), round(y)), 3, (brightness,) * 3, -1)
        cv2.imwrite(str(ws.frames_dir / f"{n}.jpg"), image)
    store = LabelStore(ws.labels_dir)
    zones = [Zone(name="far", start_s=0, end_s=0.5), Zone(name="near", start_s=0.5, end_s=9)]
    store.save_meta(
        LabelMeta(frames=FRAMES, fps=10.0, width=WIDTH, height=HEIGHT, hit_px=HIT_PX, zones=zones)
    )
    rows = []
    for n in range(FRAMES):
        hidden = n == 9
        x, y = (None, None) if hidden else TRUTH[n]
        visibility = "hidden" if hidden else "visible"
        rows.append(
            {
                "frame": n,
                "time_s": n / 10,
                "x": x,
                "y": y,
                "visibility": visibility,
                "status": "confirmed",
                "source": "manual",
            }
        )
    store.save_labels(rows)
    return ws


def test_bench_scores_the_tracker_on_the_clips_own_settings(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    monkeypatch.setattr(bench, "make_detector", lambda *a: FakeDetector())
    _clip(tmp_path)

    result = CliRunner().invoke(app, ["bench", "clip1", "--model", "fake"])
    assert result.exit_code == 0, " ".join(result.output.split())

    saved = json.loads((tmp_path / "games" / "clip1" / "benchmark" / "results.json").read_text())
    tracker = saved["fake"]["tracker"]
    # Visible frames 0-8 (9 of them): 0-6 hit; 7 is a miss; 8 is unavailable. Frame 9 is hidden,
    # so the ball reported there is wrong. Unavailable: frame 8 of 10 frames.
    assert (tracker["tp"], tracker["fp"]) == (7, 2)
    assert tracker["recall"] == pytest.approx(7 / 9)
    assert tracker["precision"] == pytest.approx(7 / 9)
    assert tracker["unavailable"] == pytest.approx(1 / 10)


def _bench(root: Path, monkeypatch, *options: str, dots=()) -> tuple[dict, str]:
    monkeypatch.setenv("SCOUT_DATA", str(root))
    monkeypatch.setattr(bench, "make_detector", lambda *a: FakeDetector())
    ws = _clip(root, dots)
    result = CliRunner().invoke(app, ["bench", "clip1", "--model", "fake", *options])
    output = " ".join(result.output.split())
    assert result.exit_code == 0, output
    return json.loads((ws.benchmark_dir / "results.json").read_text())["fake"], output


def test_bench_saves_and_prints_the_tracker_by_zone(tmp_path: Path, monkeypatch):
    saved, output = _bench(tmp_path, monkeypatch)
    far, near = saved["tracker"]["zones"]
    # far is frames 0-4, all hits. near is 5-9: two hits, a miss, unavailable, and a ball on a hidden frame.
    assert (far["frames"], far["tp"], far["fp"], far["unavailable"]) == (5, 5, 0, 0)
    assert (near["frames"], near["tp"], near["fp"]) == (4, 2, 2)
    assert (near["recall"], near["precision"], near["unavailable"]) == (0.5, 0.5, 0.2)
    assert "tracker: recall 77.8%, precision 77.8% (7 right, 2 wrong), unavailable 10.0%" in output
    assert "far recall 100% of 5, precision 100%, unavailable 0%" in output
    assert "near recall 50% of 4, precision 50%, unavailable 20%" in output


def test_a_lower_minimum_score_reaches_the_tracker(tmp_path: Path, monkeypatch):
    config = tmp_path / "low.yaml"
    # Starting is free here: a lone ball this weak isn't worth the default price.
    config.write_text("ball: {min_score: 0.05}\nball_path: {start_cost: 0}\n")
    saved, _ = _bench(tmp_path, monkeypatch, "--config", str(config))
    tracker = saved["tracker"]
    assert (tracker["tp"], tracker["fp"], tracker["unavailable"]) == (8, 2, 0)


def test_a_fixed_spot_fools_the_strongest_candidate_but_not_the_tracker(tmp_path: Path, monkeypatch):
    for n, found in list(CANDIDATES.items()):
        monkeypatch.setitem(CANDIDATES, n, [*found, (620.0, 300.0, 0.9)])
    saved, _ = _bench(tmp_path, monkeypatch)
    assert (saved["best"]["tp"], saved["best"]["fp"]) == (0, FRAMES)
    assert (saved["tracker"]["tp"], saved["tracker"]["fp"]) == (7, 2)


def test_bench_without_any_candidate(tmp_path: Path, monkeypatch):
    for n in list(CANDIDATES):
        monkeypatch.setitem(CANDIDATES, n, [])
    saved, _ = _bench(tmp_path, monkeypatch)
    tracker = saved["tracker"]
    assert (tracker["recall"], tracker["precision"], tracker["unavailable"]) == (0, 0, 1)


def test_a_ball_path_setting_reaches_the_tracker(tmp_path: Path, monkeypatch):
    config = tmp_path / "dear.yaml"
    config.write_text("ball_path: {start_cost: 100}\n")  # more than the whole clip is worth
    saved, _ = _bench(tmp_path, monkeypatch, "--config", str(config))
    tracker = saved["tracker"]
    assert (tracker["tp"], tracker["fp"], tracker["unavailable"]) == (0, 0, 1)


# The blur widens a dot this small, so the default limits, in pixels at 1080p, would reject it.
MOTION_LIMITS = "{min_area: 1, min_side: 1, max_area: 9999, max_side: 99%s}"
STEPS = ("found", "saved", "after_filters", "after_cap")


def _motion_bench(root: Path, monkeypatch, dots, motion: str = "", more: str = "") -> tuple[dict, str]:
    """The benchmark with a detector that finds nothing in frames 3 to 6, where the ball is a moving dot."""
    for n in range(3, 7):
        monkeypatch.setitem(CANDIDATES, n, [])
    config = root / "motion.yaml"
    config.write_text(f"detect: {{motion: {MOTION_LIMITS % motion}}}\n{more}\n")
    return _bench(root, monkeypatch, "--config", str(config), dots=dots)


BALL_DOTS = [(n, *TRUTH[n], 120) for n in range(3, 7)]
# Brighter than the ball, and away from it. It moves too, so it isn't a fixed spot.
OTHER_DOTS = [(n, 40 + 60 * n, 250, 250) for n in range(3, 7)]


def test_bench_shows_what_motion_adds_by_zone(tmp_path: Path, monkeypatch):
    saved, output = _motion_bench(tmp_path, monkeypatch, BALL_DOTS)
    alone, both = saved["sources"]["detector"], saved["sources"]["detector+motion"]
    # far is frames 0-4 and near is 5-9, with 9 hidden. The detector has 0-2 and 8, too weak for the filters.
    assert [[z["reachable"] for z in alone[k]["zones"]] for k in STEPS] == [[0.6, 0.25]] * 2 + [[0.6, 0]] * 2
    assert [[z["reachable"] for z in both[k]["zones"]] for k in STEPS] == [[1, 0.75]] * 2 + [[1, 0.5]] * 2
    for r in (alone, both):
        assert [z["zone"] for z in r["tracker"]["zones"]] == ["far", "near"]
    # The clip's own sources are the detector only, and the older figures are for it alone.
    assert saved["tracker"] == alone["tracker"]
    assert saved["reachable"] == alone["found"]["reachable"]
    assert "detector: reachable 44.4% > 44.4% > 33.3% > 33.3%" in output
    assert "detector+motion: reachable 88.9% > 88.9% > 77.8% > 77.8%" in output


def test_the_saved_candidates_are_the_detectors_only(tmp_path: Path, monkeypatch):
    _motion_bench(tmp_path, monkeypatch, BALL_DOTS)
    file = tmp_path / "games" / "clip1" / "benchmark" / "candidates_fake.parquet"
    assert pl.read_parquet(file)["source"].unique().to_list() == ["detector"]


@pytest.mark.parametrize(
    ("motion", "more", "lost_at"),
    [(", max_per_frame: 1", "", "saved"), ("", "ball: {max_candidates: 1}", "after_cap")],
    ids=["max_per_frame", "max_candidates"],
)
def test_bench_shows_what_each_cap_costs(tmp_path: Path, monkeypatch, motion, more, lost_at):
    saved, _ = _motion_bench(tmp_path, monkeypatch, BALL_DOTS + OTHER_DOTS, motion, more)
    both, alone = saved["sources"]["detector+motion"], saved["sources"]["detector"]
    shares = [both[k]["reachable"] for k in STEPS]
    assert shares == sorted(shares, reverse=True)
    at = STEPS.index(lost_at)
    # Until the cap, the four dots add their frames to the detector's. After it, they add nothing.
    gain = [both[k]["reachable"] - alone[k]["reachable"] for k in STEPS]
    assert gain == pytest.approx([4 / 9] * at + [0] * (4 - at))


def test_bench_without_motion_has_the_detector_only(tmp_path: Path, monkeypatch):
    saved, output = _motion_bench(tmp_path, monkeypatch, BALL_DOTS, ", enabled: false")
    assert list(saved["sources"]) == ["detector"]
    assert "detector+motion" not in output


def test_the_clips_own_sources_reach_the_tracker(tmp_path: Path, monkeypatch):
    more = "ball: {sources: [detector, motion]}\nball_path: {start_cost: 0}"
    saved, _ = _motion_bench(tmp_path, monkeypatch, BALL_DOTS, more=more)
    assert saved["tracker"] == saved["sources"]["detector+motion"]["tracker"]
    assert saved["tracker"]["tp"] > saved["sources"]["detector"]["tracker"]["tp"]


def test_a_clip_too_short_for_motion_has_no_blobs(tmp_path: Path):
    from scout_amador.core.config import load_config
    from scout_amador.pipeline.bench import motion_in_frames

    ws = _clip(tmp_path, BALL_DOTS)
    limits = {"min_area": 1, "min_side": 1, "max_area": 9999, "max_side": 99}
    c = load_config({"detect": {"motion": limits}}).detect.motion
    frames = sorted(ws.frames_dir.glob("*.jpg"), key=lambda p: int(p.stem))
    assert motion_in_frames(frames[:4], 10.0, c).is_empty()
    assert sorted(motion_in_frames(frames, 10.0, c)["frame"].unique()) == [3, 4, 5, 6]


def test_bench_keeps_the_full_width_pass_and_the_tiles_side_by_side(tmp_path: Path, monkeypatch):
    from scout_amador.detection import rfdetr

    made = []

    class RecordingRfdetr:
        """Finds the bright dot in each image it gets, and records the size of the images."""

        def __init__(self, size, long_side, weights, device):
            self.shapes = []
            made.append(self)

        def __call__(self, rgb):
            self.shapes.append(rgb.shape)
            ys, xs = np.nonzero(rgb[..., 0] >= 150)
            if not len(xs):
                return Detections(np.zeros((0, 4)), np.zeros(0), np.zeros(0, bool), np.zeros(0, bool))
            x, y = xs.mean(), ys.mean()
            box = np.array([[x - 2, y - 2, x + 2, y + 2]], float)
            return Detections(box, np.array([0.9]), np.zeros(1, bool), np.ones(1, bool))

        def describe(self):
            return {"model": "recording"}

    # The real make_detector runs; only the RF-DETR class it builds is replaced.
    monkeypatch.setattr(rfdetr, "RfdetrDetector", RecordingRfdetr)
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    ws = _clip(tmp_path, [(n, *TRUTH[n], 200) for n in range(FRAMES - 1)])  # every frame but the hidden one

    result = CliRunner().invoke(
        app, ["bench", "clip1", "--model", "rfdetr-small@1280", "--model", "rfdetr-small@1280+3tiles"]
    )
    output = " ".join(result.output.split())
    assert result.exit_code == 0, output

    saved = json.loads((ws.benchmark_dir / "results.json").read_text())
    assert list(saved) == ["rfdetr-small@1280", "rfdetr-small@1280+3tiles"]
    for name in saved:
        assert (saved[name]["best"]["tp"], saved[name]["best"]["fp"]) == (FRAMES - 1, 0)
    assert len(list(ws.benchmark_dir.glob("candidates_*.parquet"))) == 2

    single, tiled = made
    assert {shape[1] for shape in single.shapes} == {WIDTH}
    # Three narrower tiles for each image the single pass got, the warm-up included.
    assert len(tiled.shapes) == 3 * len(single.shapes)
    assert all(shape[1] < WIDTH for shape in tiled.shapes)


def test_bench_scores_rfdetr_and_wasb_side_by_side(tmp_path: Path, monkeypatch):
    import torch

    from scout_amador.detection import rfdetr
    from scout_amador.detection.wasb_net import WasbNet

    class DotFinder:
        """Finds the bright dot in each image it gets."""

        def __call__(self, rgb):
            ys, xs = np.nonzero(rgb[..., 0] >= 150)
            if not len(xs):
                return Detections(np.zeros((0, 4)), np.zeros(0), np.zeros(0, bool), np.zeros(0, bool))
            x, y = xs.mean(), ys.mean()
            box = np.array([[x - 2, y - 2, x + 2, y + 2]], float)
            return Detections(box, np.array([0.9]), np.zeros(1, bool), np.ones(1, bool))

        def describe(self):
            return {"model": "dot"}

    def heat_at_each_frames_brightest_pixel(self, x):
        """Stands in for the network: frame k's heat is high only where its red channel is brightest."""
        heats = []
        for k in range(3):
            red = x[:, 3 * k]
            top = red.flatten(1).amax(1)[:, None, None]
            heats.append(50 * (red - top + 0.01))
        return torch.stack(heats, 1)

    # The real make_detector runs. Only the RF-DETR class and the network's forward are replaced.
    monkeypatch.setattr(rfdetr, "RfdetrDetector", lambda *args: DotFinder())
    monkeypatch.setattr(WasbNet, "forward", heat_at_each_frames_brightest_pixel)
    weights = tmp_path / "wasb.pth.tar"
    torch.save({"model_state_dict": WasbNet().state_dict()}, weights)
    monkeypatch.setenv("SCOUT_DATA", str(tmp_path))
    ws = _clip(tmp_path, [(n, *TRUTH[n], 200) for n in range(FRAMES - 1)])  # every frame but the hidden one

    result = CliRunner().invoke(
        app, ["bench", "clip1", "--model", "rfdetr-small@1280", "--model", f"wasb@900:{weights}"]
    )
    output = " ".join(result.output.split())
    assert result.exit_code == 0, output

    saved = json.loads((ws.benchmark_dir / "results.json").read_text())
    rfdetr_name, wasb_name = saved
    assert rfdetr_name == "rfdetr-small@1280"
    assert wasb_name.startswith("wasb@900")
    # Each model finds the dot in each frame that has one: frame k's heat comes from frame k.
    for name in saved:
        assert saved[name]["best"]["tp"] == FRAMES - 1
    assert len(list(ws.benchmark_dir.glob("candidates_*.parquet"))) == 2


def _bench_wasb(root: Path, monkeypatch, *options: str, frames: int = FRAMES, more_dots=()):
    """Run WASB with a stand-in network on the first `frames` frames of a clip with a dot in every one."""
    import torch

    from scout_amador.detection.wasb_net import WasbNet

    monkeypatch.setattr(WasbNet, "forward", lambda self, x: 10 * (x[:, ::3] * 0.229 + 0.485 - 0.6))
    weights = root / "w.pth"
    torch.save({"model_state_dict": WasbNet().state_dict()}, weights)
    monkeypatch.setenv("SCOUT_DATA", str(root))
    ws = _clip(root, [*((n, *TRUTH[n], 255) for n in range(FRAMES)), *more_dots])
    if frames < FRAMES:
        for n in range(frames, FRAMES):
            (ws.frames_dir / f"{n}.jpg").unlink()
        store = LabelStore(ws.labels_dir)
        store.save_meta(store.meta().model_copy(update={"frames": frames}))
    return ws, CliRunner().invoke(app, ["bench", "clip1", "--model", f"wasb@640:{weights}", *options])


@pytest.mark.parametrize("frames", [9, 10, 8, 3])
def test_wasb_gives_each_frame_its_own_candidates_once(tmp_path: Path, monkeypatch, frames: int):
    ws, result = _bench_wasb(tmp_path, monkeypatch, frames=frames)
    output = " ".join(result.output.split())
    assert result.exit_code == 0, output
    [path] = ws.benchmark_dir.glob("candidates_*.parquet")
    found = pl.read_parquet(path)
    # 10 frames are the groups 0-2, 3-5, 6-8 and 7-9, and only frame 9 counts in the last.
    assert found["frame"].to_list() == list(range(frames))
    for row in found.iter_rows(named=True):
        assert (row["x"], row["y"]) == pytest.approx(TRUTH[row["frame"]], abs=2)
        assert row["time_s"] == pytest.approx(row["frame"] / 10)
    assert found["size"].null_count() == frames
    [saved] = json.loads((ws.benchmark_dir / "results.json").read_text()).values()
    assert saved["persons_per_frame"] is None
    assert saved["detector"]["window"] == "640"
    assert "ms per frame" in output and "people" not in output


def test_wasb_refuses_a_clip_of_two_frames(tmp_path: Path, monkeypatch):
    ws, result = _bench_wasb(tmp_path, monkeypatch, frames=2)
    assert result.exit_code == 1
    assert isinstance(result.exception, ScoutError)
    assert "3 frames at a time, and the clip has 2" in str(result.exception)
    assert not (ws.benchmark_dir / "results.json").exists()


def test_the_crop_of_the_settings_reaches_wasb(tmp_path: Path, monkeypatch):
    config = tmp_path / "crop.yaml"
    config.write_text("detect: {crop_top: 0.5}\n")  # 180 px: the usual dots, at y 100, are above it
    below = [(n, TRUTH[n][0], 250, 255) for n in range(FRAMES)]
    ws, result = _bench_wasb(tmp_path, monkeypatch, "--config", str(config), more_dots=below)
    assert result.exit_code == 0, f"{result.output} {result.exception!r}"
    [path] = ws.benchmark_dir.glob("candidates_*.parquet")
    found = pl.read_parquet(path)
    assert found["frame"].to_list() == list(range(FRAMES))
    assert found["y"].to_list() == pytest.approx([250] * FRAMES, abs=2)
    [saved] = json.loads((ws.benchmark_dir / "results.json").read_text()).values()
    assert saved["detector"]["crop_top"] == "0.5"


def test_wasbs_time_per_frame_is_a_third_of_a_call(tmp_path: Path, monkeypatch):
    clock = count(step=3)  # each look at the clock is 3 s after the one before
    monkeypatch.setattr(bench, "time", SimpleNamespace(perf_counter=lambda: next(clock)))
    ws, result = _bench_wasb(tmp_path, monkeypatch)
    assert result.exit_code == 0, f"{result.output} {result.exception!r}"
    [saved] = json.loads((ws.benchmark_dir / "results.json").read_text()).values()
    assert saved["ms_per_frame"] == 1000
