"""One-off: copy the three clips, labels, drafts and benchmark results from the lab into data/.

    uv run python scripts/import_lab.py ../futStAtIstic

Only reads from the lab. Stops if a clip is already in data/.
"""

import csv
import shutil
import sys
import tempfile
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.labels.importer import COLUMNS, read_draft
from scout_amador.labels.store import LabelMeta, LabelStore, Zone
from scout_amador.pipeline.register import register
from scout_amador.storage.workspace import Workspace, data_root
from scout_amador.video.encode import to_constant_rate

# Phases of clip01, as in the lab benchmark.
CLIP01_ZONES = [
    Zone(name="far sideline", start_s=0, end_s=3.45),
    Zone(name="in the air", start_s=3.45, end_s=5.7),
    Zone(name="goalmouth / post", start_s=5.7, end_s=6.8),
    Zone(name="near camera", start_s=6.8, end_s=99),
]
#: The lab scored clip01 with 20 px at its own size (1160 px high), not scaled from 1080p.
CLIP01_HIT_PX = 20.0
CLIP01_DRAFTS = {
    "astra63": "output/clip01_cropped/reviewed/ball.csv",
    "astra62": "output/astra_6_2/clip01_cropped/reviewed_ball.csv",
    "opus56": "output/opus_5_6/clip01_cropped/ball.csv",
}
TEAMS = {"clip01": "[red, blue]", "tabela": "[red, black]", "longer_video": "[blue, yellow]"}


def _source(lab_name: str) -> str:
    """The lab's names for how a position was found, in the importer's words."""
    if "interpolated" in lab_name:
        return "interpolated"
    return "manual" if "reviewed" in lab_name else "detected"


def _convert(src: Path, dst: Path) -> None:
    with open(src, newline="") as f, open(dst, "w", newline="") as g:
        out = csv.writer(g)
        out.writerow(COLUMNS)
        for r in csv.DictReader(f):
            out.writerow([r["frame"], r["time_s"], r["x"], r["y"], "visible", _source(r["source"])])


def _clip01(lab: Path, ws: Workspace) -> None:
    store, info = LabelStore(ws.labels_dir), ws.info
    size = {"frames": info.frames, "fps": info.fps, "width": info.width, "height": info.height}
    meta = LabelMeta(**size, hit_px=CLIP01_HIT_PX, zones=CLIP01_ZONES)
    store.save_meta(meta)
    with open(lab / "output/clip01_cropped/labels/ball_labels.csv", newline="") as f:
        rows = [
            {**r, "frame": int(r["frame"]), "time_s": int(r["frame"]) / info.fps} for r in csv.DictReader(f)
        ]
    store.save_labels(rows)
    with tempfile.TemporaryDirectory() as tmp:
        for name, path in CLIP01_DRAFTS.items():
            fixed = Path(tmp) / f"{name}.csv"
            _convert(lab / path, fixed)
            store.save_draft(name, read_draft(fixed, meta))
    # The lab's own JPEGs: decoding the video again could shift the benchmark.
    shutil.copytree(lab / "output/clip01_cropped/frames", ws.frames_dir)
    ws.benchmark_dir.mkdir()
    shutil.copyfile(
        lab / "output/clip01_cropped/benchmark/results.json", ws.benchmark_dir / "lab_results.json"
    )


def _reference(src: Path, ws: Workspace) -> None:
    """Opus tables kept to read, not to train on: their ball tables skip frames."""
    (ws.dir / "reference").mkdir()
    for name in ("ball.csv", "tracks.csv", "events.csv", "run.json"):
        shutil.copyfile(src / name, ws.dir / "reference" / name)


def main(lab: Path) -> None:
    root = data_root()
    taken = [c for c in TEAMS if c in Workspace.ids(root)]
    if taken:
        raise ScoutError(f"already imported: {', '.join(taken)}")
    clip01 = register(root, "clip01", lab / "samples/clip01_cropped.mp4", "clip", copy=True)
    _clip01(lab, clip01)
    tabela = register(root, "tabela", lab / "samples/tabela.mp4", "clip", copy=True)
    _reference(lab / "output/opus_5_6/tabela_low", tabela)
    with tempfile.TemporaryDirectory() as tmp:
        steady = Path(tmp) / "longer_video.mp4"
        to_constant_rate(lab / "samples/longer_video.mov", steady)
        longer = register(root, "longer_video", steady, "clip", copy=True)
    _reference(lab / "output/opus_5_6/longer_video_low", longer)
    for ws in (clip01, tabela, longer):
        (ws.dir / "config.yaml").write_text(f"teams:\n  names: {TEAMS[ws.id]}\n")
        print(f"{ws.id}: {ws.info.frames} frames at {ws.info.fps:g} fps")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    try:
        main(Path(sys.argv[1]))
    except ScoutError as e:
        raise SystemExit(f"error: {e}") from e
