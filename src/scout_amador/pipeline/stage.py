"""What a stage is, and what it is given to work with (ADR-003)."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.schemas import conform
from scout_amador.storage.workspace import Workspace


def write_table(path: Path, name: str, df: pl.DataFrame) -> None:
    """Write through a temporary file, so a crash never leaves half a table."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    conform(name, df).write_parquet(tmp, compression="zstd")
    tmp.replace(path)


def read_table(run_dir: Path, name: str) -> pl.DataFrame:
    """A table saved as one file, or as a folder of parts in order."""
    single, parts = run_dir / f"{name}.parquet", sorted((run_dir / name).glob("part-*.parquet"))
    if single.exists():
        return pl.read_parquet(single)
    if parts:
        return pl.read_parquet(parts)
    raise ScoutError(f"table {name!r} not found in {run_dir}")


@dataclass
class Context:
    workspace: Workspace
    config: EngineConfig
    out: Path
    inputs: dict[str, Path]
    say: Callable[[str], None] = lambda _: None
    #: Extra facts for the manifest, such as the model's identity.
    notes: dict = field(default_factory=dict)
    #: The lines of corrections.jsonl of the kind the stage applies. Never read the file in a stage:
    #: a line added meanwhile wouldn't be in the run key.
    corrections: list[dict] = field(default_factory=list)

    def read(self, stage: str, name: str) -> pl.DataFrame:
        return read_table(self.inputs[stage], name)

    def write(self, name: str, df: pl.DataFrame) -> None:
        write_table(self.out / f"{name}.parquet", name, df)

    def note_corrections(self, unplaced: int, problem: str) -> None:
        """Record how many corrections the stage was given, and say so if some didn't find their people."""
        self.notes["corrections"] = {"lines": len(self.corrections), "unplaced": unplaced}
        if unplaced:
            self.say(f"corrections: {unplaced} {problem}")

    def write_json(self, name: str, data: dict) -> None:
        (self.out / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")


@dataclass(frozen=True)
class Stage:
    name: str
    #: Raise it when the stage's output changes for the same input and config.
    version: int
    #: Stages whose artifacts it reads.
    after: tuple[str, ...]
    #: The settings it depends on. Anything read but not listed here breaks caching.
    settings: Callable[[EngineConfig], dict]
    run: Callable[[Context], None]
    #: Keeps finished parts after an interruption, instead of starting clean.
    resumable: bool = False
    #: Reads the source video, so its identity is part of the run key.
    reads_video: bool = False
    #: The kind of correction it applies, if any. Those lines are part of the run key.
    corrections: str | None = None
