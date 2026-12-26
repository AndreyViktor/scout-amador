"""Benchmark a detector, and the tracker on its candidates, on a labelled clip (ADR-012)."""

import json
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import cv2
import numpy as np
import polars as pl
from PIL import Image

from scout_amador.core.config import EngineConfig, MotionConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import conform, table
from scout_amador.core.types import Source
from scout_amador.detection.base import Detector
from scout_amador.detection.registry import make_detector, parse_wasb
from scout_amador.evaluation.ball import reachable, reachable_by_zone, score_top, score_tracker
from scout_amador.labels.store import LabelMeta, LabelStore
from scout_amador.motion.candidates import motion_candidates, to_gray
from scout_amador.storage.workspace import Workspace
from scout_amador.tracking.ball import filter_candidates, track_ball

from .split import refuse_holdout

if TYPE_CHECKING:
    from scout_amador.detection.wasb import Wasb

#: Candidates below this score are ignored, as in the lab benchmark.
MIN_SCORE = 0.05
PERSON_SCORE = 0.3
#: More candidates than any frame has, so a cap of this size drops nothing.
NO_CAP = 10**6


def _load(p: Path) -> np.ndarray:
    return np.array(Image.open(p).convert("RGB"))


def _detect_all(frames: list[Path], fps: float, detector: Detector) -> tuple[list[dict], float, float]:
    detector(_load(frames[0]))  # warm-up, not timed
    rows, people, times = [], [], []
    for p in frames:
        image, n = _load(p), int(p.stem)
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


def _detect_in_threes(frames: list[Path], fps: float, wasb: "Wasb") -> tuple[list[dict], float]:
    """The same rows from WASB, without a size, and the time per frame.

    Each frame gets its heat once. When the number of frames isn't a multiple of 3, the last group starts
    earlier, and only its new frames count.
    """
    if len(frames) < 3:
        raise ScoutError(f"WASB takes 3 frames at a time, and the clip has {len(frames)}")
    wasb([_load(p) for p in frames[:3]])  # warm-up, not timed
    rows, times = [], []
    for start in range(0, len(frames), 3):
        first = min(start, len(frames) - 3)
        group = frames[first : first + 3]
        images = [_load(p) for p in group]
        t0 = time.perf_counter()
        found = wasb(images)
        times.append((time.perf_counter() - t0) / 3)
        for p, candidates in list(zip(group, found, strict=True))[start - first :]:
            n = int(p.stem)
            for x, y, score in candidates.tolist():
                at = {"frame": n, "time_s": n / fps, "x": x, "y": y}
                rows.append({**at, "score": score, "source": Source.DETECTOR.value})
    return rows, 1000 * float(np.median(times))


def motion_in_frames(frames: list[Path], fps: float, c: MotionConfig) -> pl.DataFrame:
    """Every motion blob in the extracted frames, strongest first in each, without `max_per_frame`.

    As in the detect stage, the first and last `lag` frames have none.
    """
    every = c.model_copy(update={"max_per_frame": NO_CAP})
    held: deque[tuple[int, np.ndarray]] = deque(maxlen=2 * c.lag + 1)
    rows = []
    for p in frames:
        image = cv2.imread(str(p))
        if image is None:
            raise ScoutError(f"can't read the frame {p}")
        held.append((int(p.stem), to_gray(image)))
        if len(held) < held.maxlen:
            continue
        n, now = held[c.lag]
        for x, y, score in motion_candidates(held[0][1], now, held[-1][1], every).tolist():
            at = {"frame": n, "time_s": n / fps, "x": x, "y": y}
            rows.append({**at, "score": score, "source": Source.MOTION.value})
    return table("ball_candidates", rows)


def as_saved(found: pl.DataFrame, c: MotionConfig) -> pl.DataFrame:
    """The candidates that the detect stage would save: `max_per_frame` limits the blobs only."""
    rank = pl.int_range(pl.len()).over("frame", "source")
    return found.filter((pl.col("source") != Source.MOTION.value) | (rank < c.max_per_frame))


def score_sources(found: pl.DataFrame, labels: pl.DataFrame, meta: LabelMeta, config: EngineConfig) -> dict:
    """The detector alone, and with motion: what is reachable after each step, and the tracker's score.

    `found` has every candidate of both sources. The steps are the engine's, in its order: `found`, `saved`
    by the detect stage, `after_filters` and `after_cap`. They use the clip's own settings, but not
    its `ball.sources`.
    """
    pitch = config.pitch
    saved = as_saved(found, config.detect.motion)
    frames = table("frames", [{"frame": n, "time_s": n / meta.fps} for n in range(meta.frames)])
    chosen = {"detector": [Source.DETECTOR]}
    if config.detect.motion.enabled:
        chosen["detector+motion"] = [Source.DETECTOR, Source.MOTION]

    def score(sources: list[Source]) -> dict:
        ball = config.ball.model_copy(update={"sources": sources})

        def reach(candidates: pl.DataFrame) -> dict:
            mine = candidates.filter(pl.col("source").is_in([s.value for s in sources]))
            return reachable_by_zone(mine, labels, meta.hit_px, meta.fps, meta.zones)

        def filtered(c) -> pl.DataFrame:
            return filter_candidates(saved, meta.frames, meta.height, c, pitch.polygon, pitch.ball_margin)

        tracked = track_ball(
            frames, saved, meta.height, ball, pitch.polygon, pitch.ball_margin, config.ball_path
        )
        return {
            "found": reach(found),
            "saved": reach(saved),
            "after_filters": reach(filtered(ball.model_copy(update={"max_candidates": NO_CAP}))),
            "after_cap": reach(filtered(ball)),
            "tracker": score_tracker(tracked, labels, meta.hit_px, meta.fps, meta.zones),
        }

    return {name: score(sources) for name, sources in chosen.items()}


def run_benchmark(
    ws: Workspace, spec: str, config: EngineConfig, say: Callable[[str], None] = lambda _: None
) -> dict:
    """Score one model spec, and add the result to the clip's benchmark/results.json."""
    refuse_holdout(ws)
    store = LabelStore(ws.labels_dir)
    meta, labels = store.meta(), store.labels()
    if labels is None:
        raise ScoutError(f"{ws.id!r} has no ball labels; use `scout label {ws.id}`")
    frames = sorted(ws.frames_dir.glob("*.jpg"), key=lambda p: int(p.stem))
    if len(frames) != meta.frames:
        raise ScoutError(f"expected {meta.frames} extracted frames in {ws.frames_dir}, found {len(frames)}")

    say(f"{spec}: {len(frames)} frames")
    if wasb := parse_wasb(spec):
        from scout_amador.detection.wasb import Wasb  # loads torch

        detector = Wasb(*wasb, config.detect.device, config.detect.crop_top)
        (rows, ms), people = _detect_in_threes(frames, meta.fps, detector), None
    else:
        detector = make_detector(spec, config.detect.device, config.detect.crop_top)
        rows, ms, people = _detect_all(frames, meta.fps, detector)
    candidates = table("ball_candidates", rows)
    result = score_top(candidates, labels, meta.hit_px, meta.fps, meta.zones)
    ball = config.ball.model_copy(update={"min_score": MIN_SCORE, "sources": [Source.DETECTOR]})
    uncapped = ball.model_copy(update={"max_candidates": NO_CAP})
    pitch = config.pitch

    def reach(c) -> float:
        kept = filter_candidates(candidates, meta.frames, meta.height, c, pitch.polygon, pitch.ball_margin)
        return reachable(kept, labels, meta.hit_px)

    found = candidates
    if config.detect.motion.enabled:
        say("looking for motion")
        found = pl.concat([candidates, motion_in_frames(frames, meta.fps, config.detect.motion)])
    saved = as_saved(found, config.detect.motion)
    numbers = [int(p.stem) for p in frames]
    seen = table("frames", [{"frame": n, "time_s": n / meta.fps} for n in numbers])
    # With the clip's own `ball` and `ball_path` settings, as the `ball` stage does.
    # MIN_SCORE is only for the figures above.
    tracked = track_ball(
        seen, saved, meta.height, config.ball, pitch.polygon, pitch.ball_margin, config.ball_path
    )

    result |= {
        "tracker": score_tracker(tracked, labels, meta.hit_px, meta.fps, meta.zones),
        "sources": score_sources(found, labels, meta, config),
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
