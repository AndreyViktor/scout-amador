"""`scout export <clip>`: reviewed ball labels as a COCO folder for box detectors (ADR-018).

The folder is read back with supervision's own COCO reader, not with a reader of ours.
"""

from pathlib import Path

import cv2
import numpy as np
import pytest
from typer.testing import CliRunner

from scout_amador.labels.store import LabelMeta, LabelStore
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

FRAMES = 12
WIDTH, HEIGHT = 320, 240
# Frame n has its ball at POS[n]: a bright dot in the JPEG, and a reviewed visible label at the same place.
POS = {n: (20.0 + 10 * n, 30.0 + 5 * n) for n in range(FRAMES)}


def _clip(root: Path) -> Workspace:
    ws = Workspace(root, "clip1")
    source = SourceFile(path="missing.mp4", frames=FRAMES, fingerprint="abc")
    ws.create(GameInfo(id="clip1", kind="clip", fps=10.0, width=WIDTH, height=HEIGHT, files=[source]))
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
