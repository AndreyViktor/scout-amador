"""Time the detector in several ways, and the engine's own loop, on this machine (ADR-010)."""

import contextlib
import time
from collections.abc import Callable

import cv2
import numpy as np
import polars as pl

from scout_amador.core.config import DetectConfig, EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import conform, table
from scout_amador.detection.base import Detections, Detector, Unsupported
from scout_amador.detection.registry import make_detector
from scout_amador.detection.rfdetr import device_name
from scout_amador.storage.workspace import Workspace
from scout_amador.video.reader import Video, read_frames

from .detect import detect_chunk

FILE = "speed.csv"

Batch = Callable[[list[np.ndarray]], list[Detections]]


class _TimeUp(Exception):
    """Ends the engine's loop. Never leaves this module."""


class _Timed:
    """A detector that adds up its own time, and ends the loop around it when the time is up."""

    def __init__(self, detector: Detector, seconds: float):
        self._detector, self._seconds = detector, seconds
        self.calls, self.inside = 0, 0.0
        self._start = time.perf_counter()

    def __call__(self, rgb: np.ndarray) -> Detections:
        t0 = time.perf_counter()
        if self.calls and t0 - self._start >= self._seconds:
            raise _TimeUp
        found = self._detector(rgb)
        self.inside += time.perf_counter() - t0
        self.calls += 1
        return found


def _time_decode(video: Video, c: DetectConfig, seconds: float) -> dict:
    """Read the video as the detect stage does. With motion on, that is every frame, whatever `every` is."""
    done, start = 0, time.perf_counter()
    for n, _ in read_frames(video, every=1 if c.motion.enabled else c.every):
        done += n % c.every == 0
        if time.perf_counter() - start >= seconds:
            break
    return {"frames": done, "ms_per_frame": 1000 * (time.perf_counter() - start) / done}


def _time_engine(ws: Workspace, video: Video, detector: Detector, c: DetectConfig, seconds: float) -> dict:
    """Run the detect stage's own loop. `wait_ms` is the time spent outside the detector."""
    start, timed = time.perf_counter(), _Timed(detector, seconds)
    with contextlib.suppress(_TimeUp):
        detect_chunk(video, 0, ws.info.frames, ws.info.fps, timed, c)
    total = time.perf_counter() - start
    return {
        "frames": timed.calls,
        "ms_per_frame": 1000 * total / timed.calls,
        "wait_ms": 1000 * (total - timed.inside) / timed.calls,
    }


def _time_batches(prepare: Callable[[], Batch], images: list[np.ndarray], seconds: float) -> dict:
    """Time a way of running the detector. Building it and its first call count as set-up."""
    t0 = time.perf_counter()
    try:
        run = prepare()
        run(images)
        done, start = 0, time.perf_counter()
        while not done or time.perf_counter() - start < seconds:
            run(images)
            done += len(images)
        total = time.perf_counter() - start
    except Unsupported as e:
        return {"note": str(e)}
    return {"frames": done, "ms_per_frame": 1000 * total / done, "setup_s": start - t0}


def _first_images(video: Video, count: int) -> list[np.ndarray]:
    """The first frames as RGB, repeated if the video is shorter."""
    found = [cv2.cvtColor(image, cv2.COLOR_BGR2RGB) for _, image in read_frames(video, 0, count)]
    if not found:
        raise ScoutError("the video has no frames to read")
    return [found[i % len(found)] for i in range(count)]


def run_speed(
    ws: Workspace, config: EngineConfig, say: Callable[[str], None] = lambda _: None
) -> pl.DataFrame:
    """Measure, and write benchmark/speed.csv again after each row, so a crash keeps what was measured."""
    c, seconds, batches = config.detect, config.speed.seconds, sorted(set(config.speed.batches))
    video = ws.videos()
    images = _first_images(video, batches[-1])
    height, width = images[0].shape[:2]

    say(f"loading {c.model}")
    t0 = time.perf_counter()
    detector = make_detector(c.model, c.device, c.crop_top)
    detector(images[0])  # warm-up
    setup = time.perf_counter() - t0
    device = device_name(c.device)
    rows: list[dict] = []

    def add(result: dict, **what) -> None:
        rows.append({"device": device, **what, **result})
        ws.benchmark_dir.mkdir(exist_ok=True)
        conform("speed", table("speed", rows)).write_csv(ws.benchmark_dir / FILE, float_precision=3)

    say("reading the video")
    add(_time_decode(video, c, seconds), measure="decode")

    say("the engine's own loop")
    engine = _time_engine(ws, video, detector, c, seconds)
    add({**engine, "setup_s": setup}, measure="engine", runtime="pytorch", precision="full", batch=1)

    for half in (False, True):
        precision = "half" if half else "full"
        for size in batches:
            say(f"{precision} precision, batch of {size}")
            result = _time_batches(
                lambda half=half: lambda images: detector.batch(images, half), images[:size], seconds
            )
            add(result, measure="detector", runtime="pytorch", precision=precision, batch=size)

    size = batches[-1]  # one engine only: each batch size needs its own build
    say(f"TensorRT, batch of {size}")
    result = _time_batches(lambda: detector.tensorrt(size, height, width), images, seconds)
    add(result, measure="detector", runtime="tensorrt", precision="half", batch=size)
    return table("speed", rows)
