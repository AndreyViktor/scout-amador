import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from scout_amador.core.config import EngineConfig, load_config
from scout_amador.storage.workspace import GameInfo, SourceFile, Workspace

REPO = Path(__file__).parents[1]
FPS = 10.0


@pytest.fixture
def config() -> EngineConfig:
    return load_config()


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """A registered game whose video doesn't exist."""
    ws = Workspace(tmp_path, "game1")
    source = SourceFile(path="missing.mp4", frames=40, fingerprint="abc")
    ws.create(GameInfo(id="game1", kind="clip", fps=FPS, width=320, height=240, files=[source]))
    return ws


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """25 frames at 10 fps with a bright dot moving 8 px a frame. Frame n has brightness n in the corner."""
    path = tmp_path / "dot.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (320, 240))
    for n in range(25):
        image = np.zeros((240, 320, 3), np.uint8)
        image[:40, :40] = n * 10
        cv2.circle(image, (60 + 8 * n, 120), 3, (255, 255, 255), -1)
        writer.write(image)
    writer.release()
    return path


@pytest.fixture
def clip01() -> Workspace:
    root = Path(os.environ.get("SCOUT_DATA", REPO / "data"))
    if "clip01" not in Workspace.ids(root):
        pytest.skip("clip01 isn't in data/")
    return Workspace.open(root, "clip01")
