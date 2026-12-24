"""Benchmark a detector, and the tracker on its candidates, on a labelled clip (ADR-012)."""

import json
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import conform, table
from scout_amador.core.types import Source
from scout_amador.detection.base import Detector
from scout_amador.detection.registry import make_detector
from scout_amador.evaluation.ball import reachable, score_top, score_tracker
from scout_amador.labels.store import LabelStore
from scout_amador.storage.workspace import Workspace
from scout_amador.tracking.ball import filter_candidates, track_ball

#: Candidates below this score are ignored, as in the lab benchmark.
MIN_SCORE = 0.05
PERSON_SCORE = 0.3


def _detect_all(frames: list[Path], fps: float, detector: Detector) -> tuple[list[dict], float, float]:
    def load(p: Path) -> np.ndarray:
        return np.array(Image.open(p).convert("RGB"))

    detector(load(frames[0]))  # warm-up, not timed
    rows, people, times = [], [], []
    for p in frames:
        image, n = load(p), int(p.stem)
        t0 = time.perf_counter()
        d = detector(image)
        times.append(time.perf_counter() - t0)
        people.append(int((d.is_person & (d.score >= PERSON_SCORE)).sum()))
        keep = d.is_ball & (d.score >= MIN_SCORE)
        for (x1, y1, x2, y2), s in zip(d.xyxy[keep].astype(float), d.score[keep], strict=True):
            at = {"frame": n, "time_s": n / fps, "x": (x1 + x2) / 2, "y": (y1 + y2) / 2}
            at["size"] = max(x2 - x1, y2 - y1)
            rows.append({**at, "score": float(s), "source": Source.DETECTOR.value})
    return rows, 1000 * float(np.median(times)), float(np.mean(people))


def run_benchmark(
    ws: Workspace, spec: str, config: EngineConfig, say: Callable[[str], None] = lambda _: None
) -> dict:
    """Score one model spec, and add the result to the clip's benchmark/results.json."""
    store = LabelStore(ws.labels_dir)
    meta, labels = store.meta(), store.labels()
    if labels is None:
        raise ScoutError(f"{ws.id!r} has no ball labels; use `scout label {ws.id}`")
    frames = sorted(ws.frames_dir.glob("*.jpg"), key=lambda p: int(p.stem))
    if len(frames) != meta.frames:
        raise ScoutError(f"expected {meta.frames} extracted frames in {ws.frames_dir}, found {len(frames)}")

    say(f"{spec}: {len(frames)} frames")
    detector = make_detector(spec, config.detect.device, config.detect.crop_top)
    rows, ms, people = _detect_all(frames, meta.fps, detector)
    candidates = table("ball_candidates", rows)
    result = score_top(candidates, labels, meta.hit_px, meta.fps, meta.zones)
    ball = config.ball.model_copy(update={"min_score": MIN_SCORE, "sources": [Source.DETECTOR]})
    uncapped = ball.model_copy(update={"max_candidates": 10**6})
    pitch = config.pitch

    def reach(c) -> float:
        kept = filter_candidates(candidates, meta.frames, meta.height, c, pitch.polygon, pitch.ball_margin)
        return reachable(kept, labels, meta.hit_px)

    numbers = [int(p.stem) for p in frames]
    seen = table("frames", [{"frame": n, "time_s": n / meta.fps} for n in numbers])
    # With the clip's own `ball` and `ball_path` settings, as the `ball` stage does.
    # MIN_SCORE is only for the figures above.
    tracked = track_ball(
        seen, candidates, meta.height, config.ball, pitch.polygon, pitch.ball_margin, config.ball_path
    )

    result |= {
        "tracker": score_tracker(tracked, labels, meta.hit_px, meta.fps, meta.zones),
        "hit_px": meta.hit_px,
        "candidates_per_frame": len(rows) / meta.frames,
        "reachable_after_filters": reach(uncapped),
        "reachable_after_cap": reach(ball),
        "ms_per_frame": ms,
        "persons_per_frame": people,
        "detector": detector.describe(),
    }
    ws.benchmark_dir.mkdir(exist_ok=True)
    name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in spec)
    conform("ball_candidates", candidates).write_parquet(ws.benchmark_dir / f"candidates_{name}.parquet")
    path = ws.benchmark_dir / "results.json"
    results = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps(results | {spec: result}, indent=1) + "\n")
    return result
