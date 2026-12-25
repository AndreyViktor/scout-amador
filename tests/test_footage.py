"""Checks on the clips copied from the lab. Skipped when they aren't in data/."""

import csv

import pytest

from scout_amador.core.errors import ScoutError
from scout_amador.labels.importer import COLUMNS, read_draft
from scout_amador.labels.store import LabelStore
from scout_amador.pipeline.label import label_meta, open_session
from scout_amador.storage.workspace import Workspace

pytestmark = pytest.mark.footage


def test_the_label_tool_opens_the_migrated_labels(clip01):
    session = open_session(clip01, None, lambda _: None)
    data = session.payload()
    assert len(data["labels"]) == data["n"] == 247
    assert {r["status"] for r in data["labels"]} == {"confirmed", "corrected"}
    # Newer drafts may be there too.
    assert set(data["sources"]) >= {"astra62", "astra63", "opus56"}


def test_estimates_in_the_drafts_stay_estimates(clip01):
    opus = LabelStore(clip01.labels_dir).drafts()["opus56"]
    assert opus["state"].value_counts().sort("state").rows() == [("detected", 185), ("inferred", 62)]


def test_the_15_fps_draft_of_longer_video_is_rejected(clip01, tmp_path):
    ws = Workspace.open(clip01.dir.parents[1], "longer_video")
    raw = ws.dir / "reference" / "ball.csv"
    with pytest.raises(ScoutError, match="columns must be"):
        read_draft(raw, label_meta(ws))
    # In the right columns, it still has only every other frame.
    fixed = tmp_path / "fixed.csv"
    with open(raw, newline="") as f, open(fixed, "w", newline="") as g:
        out = csv.writer(g)
        out.writerow(COLUMNS)
        for r in csv.DictReader(f):
            seen = r["x"] != ""
            row = [round(float(r["time_s"]) * ws.info.fps), r["time_s"], r["x"], r["y"]]
            out.writerow([*row, "visible" if seen else "hidden", "detected" if seen else ""])
    with pytest.raises(ScoutError, match="every frame is needed"):
        read_draft(fixed, label_meta(ws))
