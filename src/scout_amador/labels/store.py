"""Ball labels and drafts of one clip, in the clip's labels/ folder."""

import math
from pathlib import Path

import polars as pl
from pydantic import BaseModel, ConfigDict

from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import conform
from scout_amador.core.types import LabelStatus, State, Visibility


class Zone(BaseModel):
    """A part of the clip scored on its own, such as the ball in the air."""

    name: str
    start_s: float
    end_s: float


class LabelMeta(BaseModel):
    """Facts about a labelled clip that scoring needs."""

    model_config = ConfigDict(extra="forbid")

    frames: int
    fps: float
    width: int
    height: int
    hit_px: float
    zones: list[Zone] = []


def default_hit_px(height: int) -> float:
    """The 20 px rule, defined at 1080p, scaled to this height."""
    return 20.0 * height / 1080


def state_of(status: str, visibility: str, source: str, has_position: bool) -> str:
    if status != LabelStatus.DRAFT:
        return State.REVIEWED.value
    if not has_position:
        return State.UNAVAILABLE.value
    # Interpolated and hand-placed draft positions are estimates until someone looks (ADR-005).
    return (State.DETECTED if source.endswith("detected") else State.INFERRED).value


def check_draft_name(name: str) -> None:
    """A draft's name becomes a file name, so it must not lead out of the folder."""
    if not name.replace("-", "").replace("_", "").isalnum():
        raise ScoutError("a draft name may only have letters, digits, - and _")


class LabelStore:
    def __init__(self, folder: Path):
        self.folder = folder
        self.labels_path = folder / "ball.parquet"
        self.drafts_dir = folder / "drafts"
        self._meta_path = folder / "meta.json"

    def meta(self) -> LabelMeta:
        if not self._meta_path.exists():
            raise ScoutError(f"no label metadata in {self.folder}; run `scout label` on this clip first")
        return LabelMeta.model_validate_json(self._meta_path.read_text())

    def has_meta(self) -> bool:
        return self._meta_path.exists()

    def save_meta(self, meta: LabelMeta) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._meta_path.write_text(meta.model_dump_json(indent=2) + "\n")

    def drafts(self) -> dict[str, pl.DataFrame]:
        return {p.stem: pl.read_parquet(p) for p in sorted(self.drafts_dir.glob("*.parquet"))}

    def save_draft(self, name: str, df: pl.DataFrame) -> Path:
        return self._write(self.drafts_dir / f"{name}.parquet", df)

    def labels(self) -> pl.DataFrame | None:
        return pl.read_parquet(self.labels_path) if self.labels_path.exists() else None

    def save_labels(self, rows: list[dict]) -> None:
        """Rows as the label tool sends them: an empty x and y mean no position."""
        full = []
        for r in rows:
            x, y = (None if r[k] in ("", None) else float(r[k]) for k in ("x", "y"))
            state = state_of(r["status"], r["visibility"], r["source"], x is not None)
            full.append({**r, "x": x, "y": y, "state": state})
        self._write(self.labels_path, pl.DataFrame(full, infer_schema_length=None))

    def _write(self, path: Path, df: pl.DataFrame) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        conform("ball_labels", df).write_parquet(tmp)
        tmp.replace(path)
        return path


def blank_labels(meta: LabelMeta, draft: pl.DataFrame | None, draft_name: str = "") -> list[dict]:
    """Starting labels for a clip: the draft's positions, all still to review."""
    rows = []
    known = {r["frame"]: r for r in draft.iter_rows(named=True)} if draft is not None else {}
    for f in range(meta.frames):
        d = known.get(f)
        placed = d is not None and d["x"] is not None
        rows.append(
            {
                "frame": f,
                "time_s": f / meta.fps,
                "x": round(d["x"], 1) if placed else "",
                "y": round(d["y"], 1) if placed else "",
                "visibility": Visibility.UNKNOWN.value,
                "status": LabelStatus.DRAFT.value,
                "source": f"{draft_name}:{d['source']}" if placed else "",
            }
        )
    return rows


def for_tool(df: pl.DataFrame) -> list[dict]:
    """Label rows as the label tool expects them."""
    return [
        {k: ("" if v is None or (isinstance(v, float) and math.isnan(v)) else v) for k, v in r.items()}
        for r in df.drop("state").iter_rows(named=True)
    ]
