"""The one way for model drafts to come in: a fixed CSV format, checked in full (ADR-011).

Columns: frame,time_s,x,y,visibility,source - one row for every frame of the clip, in order.
"""

import csv
import math
from pathlib import Path

import polars as pl

from scout_amador.core.errors import ScoutError
from scout_amador.core.types import LabelStatus, Visibility

from .store import LabelMeta, state_of

COLUMNS = ["frame", "time_s", "x", "y", "visibility", "source"]
SOURCES = ("detected", "interpolated", "manual")
VISIBILITIES = (Visibility.VISIBLE, Visibility.HIDDEN, Visibility.OUT)
MAX_SHOWN = 5


def read_draft(path: Path, meta: LabelMeta) -> pl.DataFrame:
    """Read and check a draft. Raises with every kind of problem found, not only the first."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            columns, rows = reader.fieldnames or [], list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise ScoutError(f"cannot read draft {path}: {e}") from e
    problems = []
    if list(columns) != COLUMNS:
        problems.append(f"columns must be {','.join(COLUMNS)}; got {','.join(columns)}")
    if len(rows) != meta.frames:
        problems.append(f"every frame is needed: expected {meta.frames} rows, got {len(rows)}")
    if not problems:
        checked = [_check_row(i, r, meta) for i, r in enumerate(rows)]
        bad = [e for _, e in checked if e]
        problems = bad[:MAX_SHOWN] + ([f"and {len(bad) - MAX_SHOWN} more"] if len(bad) > MAX_SHOWN else [])
    if problems:
        raise ScoutError(f"draft {path.name} rejected:\n  - " + "\n  - ".join(problems))
    return pl.DataFrame([r for r, _ in checked], infer_schema_length=None)


def _check_row(i: int, r: dict, meta: LabelMeta) -> tuple[dict, str | None]:
    try:
        frame, time_s = int(r["frame"]), float(r["time_s"])
        x, y = (float(r[k]) if r[k] else None for k in ("x", "y"))
    except (TypeError, ValueError):
        return {}, f"row {i + 1}: frame, time_s, x and y must be numbers"
    error = None
    if frame != i:
        error = f"row {i + 1}: expected frame {i}, got {frame}"
    elif not abs(time_s - i / meta.fps) <= 0.5 / meta.fps:
        error = f"frame {i}: time_s {time_s} doesn't match {i / meta.fps:.3f} at {meta.fps:g} fps"
    elif r["visibility"] not in VISIBILITIES:
        error = f"frame {i}: visibility must be one of {', '.join(VISIBILITIES)}"
    elif (x is None) != (y is None):
        error = f"frame {i}: x and y must be given together"
    elif (x is None) == (r["visibility"] == Visibility.VISIBLE):
        error = f"frame {i}: a visible ball needs a position, and a ball that isn't visible can't have one"
    elif x is not None and not (_within(x, meta.width) and _within(y, meta.height)):
        error = f"frame {i}: position {x:g},{y:g} is outside the {meta.width}x{meta.height} frame"
    elif (x is None) != (r["source"] == "") or (x is not None and r["source"] not in SOURCES):
        error = f"frame {i}: source must be one of {', '.join(SOURCES)}, or empty without a position"
    if error:
        return {}, error
    status = LabelStatus.DRAFT.value
    state = state_of(status, r["visibility"], r["source"], x is not None)
    row = {"frame": frame, "time_s": i / meta.fps, "x": x, "y": y, "visibility": r["visibility"]}
    return {**row, "status": status, "source": r["source"], "state": state}, None


def _within(v: float, size: int) -> bool:
    return math.isfinite(v) and 0 <= v <= size
