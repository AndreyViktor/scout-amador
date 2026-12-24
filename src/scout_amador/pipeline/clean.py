"""Find and remove the run folders that no current run uses (ADR-003: they pile up otherwise)."""

import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.storage.workspace import Workspace

from .runner import MANIFEST, latest_runs


@dataclass(frozen=True)
class OldRun:
    dir: Path
    made: datetime
    #: How long the stage took, which is what removing it costs if its settings are used again.
    seconds: float
    bytes: int


def old_runs(ws: Workspace) -> tuple[list[OldRun], list[Path]]:
    """The finished runs that no record names, and the unfinished folders. Changes nothing.

    An unfinished folder may be running now, or hold chunks that `detect` resumes from.
    """
    current = _current(ws)
    old, unfinished = [], []
    for stage in _folders(ws.runs_dir):
        for folder in _folders(stage):
            if folder in current:
                continue
            if (folder / MANIFEST).exists():
                old.append(_old_run(folder))
            else:
                unfinished.append(folder)
    return old, unfinished


def remove_runs(runs: list[OldRun]) -> None:
    for run in runs:
        try:
            shutil.rmtree(run.dir)
        except OSError as e:
            raise ScoutError(f"can't remove {run.dir}: {e}") from e


def _current(ws: Workspace) -> set[Path]:
    """The folders named by any record: each pipeline keeps its own, and all of them count."""
    records = [p for p in sorted(ws.runs_dir.glob("*.json")) if not p.name.startswith(".")]
    if not records:
        latest_runs(ws)  # raises: without a record, nothing says which folders are current
    current: set[Path] = set()
    for path in records:
        try:
            folders = latest_runs(ws, path.stem).values()
        except (OSError, ValueError, TypeError, AttributeError) as e:
            raise ScoutError(f"can't tell which runs are current: {path} can't be read ({e})") from e
        if not folders:
            raise ScoutError(f"can't tell which runs are current: {path} names none")
        current.update(folders)
    return current


def _folders(parent: Path) -> list[Path]:
    return [p for p in sorted(parent.iterdir()) if p.is_dir() and not p.is_symlink()]


def _old_run(folder: Path) -> OldRun:
    path = folder / MANIFEST
    try:
        manifest = json.loads(path.read_text())
        return OldRun(
            dir=folder,
            made=datetime.fromisoformat(manifest["started_at"]),
            seconds=float(manifest["seconds"]),
            bytes=sum(manifest["outputs"].values()),
        )
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as e:
        raise ScoutError(f"{path} can't be read ({e!r}); nothing was removed") from e
