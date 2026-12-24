"""`scout bench <clip> --model <spec>`: the detector's score and the tracker's, on a labelled clip."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.cli.main import app
from scout_amador.detection.base import Detections
from scout_amador.labels.store import LabelMeta, LabelStore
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


def _clip(root: Path) -> Workspace:
    ws = Workspace(root, "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=10.0, width=WIDTH, height=HEIGHT, files=[source]))
    ws.frames_dir.mkdir()
    for n in range(FRAMES):
        image = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        image[:40, :40] = n * 10
        cv2.imwrite(str(ws.frames_dir / f"{n}.jpg"), image)
    store = LabelStore(ws.labels_dir)
    store.save_meta(LabelMeta(frames=FRAMES, fps=10.0, width=WIDTH, height=HEIGHT, hit_px=HIT_PX))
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
