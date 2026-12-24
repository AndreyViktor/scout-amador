"""The detect stage: the only one that reads the full video. Everything pixel-based is saved here."""

import time
from collections import deque
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from scout_amador.core.config import DetectConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import table
from scout_amador.core.types import Source
from scout_amador.detection.base import Detector
from scout_amador.detection.registry import make_detector
from scout_amador.motion.candidates import motion_candidates, to_gray
from scout_amador.teams.color import torso_histogram
from scout_amador.video.reader import Video, read_frames

from .stage import Context, write_table

#: "frames" is written last: its part marks the chunk as finished.
TABLES = ("persons", "ball_candidates", "frames")
#: More people than any frame has, so det_id is unique in the game. Tiles can give more boxes than this,
#: but only people get an id.
IDS_PER_FRAME = 1000

Window = tuple[int, np.ndarray, np.ndarray | None, np.ndarray, np.ndarray | None]


def windows(video: Video, start: int, stop: int, lag: int) -> Iterator[Window]:
    """Yield (frame, image, gray lag frames before, gray, gray lag frames after) for start to stop - 1.

    Reads lag frames past both ends, so results don't depend on where chunks begin.
    """
    first = max(0, start - lag)
    held: deque[tuple[int, np.ndarray, np.ndarray]] = deque(maxlen=2 * lag + 1)
    last = first - 1

    def window(n: int) -> Window:
        base = held[0][0]
        _, image, gray = held[n - base]
        before = held[n - lag - base][2] if n - lag >= base else None
        after = held[n + lag - base][2] if n + lag <= last else None
        return n, image, before, gray, after

    for i, image in read_frames(video, first, stop + lag):
        held.append((i, image, to_gray(image)))
        last = i
        if start <= i - lag < stop:
            yield window(i - lag)
    for n in range(max(start, last - lag + 1), min(stop, last + 1)):
        yield window(n)


def detect_chunk(
    video: Video, start: int, stop: int, fps: float, detector: Detector, c: DetectConfig
) -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {name: [] for name in TABLES}
    if c.motion.enabled:
        source = (w for w in windows(video, start, stop, c.motion.lag) if w[0] % c.every == 0)
    else:
        source = ((n, image, None, None, None) for n, image in read_frames(video, start, stop, c.every))
    for n, image, before, gray, after in source:
        at = {"frame": n, "time_s": n / fps}
        rows["frames"].append(at)
        found = detector(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

        people = found.is_person & (found.score >= c.min_person_score)
        for k, (box, score) in enumerate(zip(found.xyxy[people], found.score[people], strict=True)):
            x1, y1, x2, y2 = (float(v) for v in box)
            person = {"det_id": n * IDS_PER_FRAME + k, "x1": x1, "y1": y1, "x2": x2, "y2": y2}
            rows["persons"].append(
                {**at, **person, "score": float(score), "torso": torso_histogram(image, box)}
            )

        balls = found.is_ball & (found.score >= c.min_ball_score)
        spots = [
            ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, s, Source.DETECTOR, max(b[2] - b[0], b[3] - b[1]))
            for b, s in zip(found.xyxy[balls], found.score[balls], strict=True)
        ]
        if before is not None and after is not None:
            spots += [(*m, Source.MOTION, None) for m in motion_candidates(before, gray, after, c.motion)]
        rows["ball_candidates"] += [
            {
                **at,
                "x": float(x),
                "y": float(y),
                "size": None if size is None else float(size),
                "score": float(s),
                "source": src.value,
            }
            for x, y, s, src, size in spots
        ]
    return rows


def run_detect(ctx: Context) -> None:
    info, c = ctx.workspace.info, ctx.config.detect
    size = max(1, round(c.chunk_seconds * info.fps))
    chunks = [(i, a, min(a + size, info.frames)) for i, a in enumerate(range(0, info.frames, size))]

    def part(name: str, i: int) -> Path:
        return ctx.out / name / f"part-{i:05d}.parquet"

    todo = [c_ for c_ in chunks if not all(part(name, c_[0]).exists() for name in TABLES)]
    ctx.notes["chunks"] = {"total": len(chunks), "run": len(todo)}
    if not todo:
        return
    video = ctx.workspace.videos()
    detector = make_detector(c.model, c.device, c.crop_top)
    ctx.notes["detector"] = detector.describe()
    for i, start, stop in todo:
        t0 = time.perf_counter()
        rows = detect_chunk(video, start, stop, info.fps, detector, c)
        got, expected = len(rows["frames"]), sum(n % c.every == 0 for n in range(start, stop))
        if got != expected:
            raise ScoutError(f"chunk {i}: expected {expected} frames of {info.id!r}, got {got}")
        for name in TABLES:
            write_table(part(name, i), name, table(name, rows[name]))
        rate = got / (time.perf_counter() - t0)
        ctx.say(f"  chunk {i + 1}/{len(chunks)}: {got} frames, {rate:.1f} fps")
