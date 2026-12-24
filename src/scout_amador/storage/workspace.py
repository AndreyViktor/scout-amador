"""Where everything about one game or clip lives on disk. Layout: docs/data-model.md."""

import hashlib
import os
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from scout_amador.core.errors import ScoutError

_EDGE = 1024 * 1024
_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")


class SourceFile(BaseModel):
    """One video file. A relative path is inside the workspace."""

    model_config = ConfigDict(extra="forbid")

    path: str
    frames: int
    fingerprint: str


class GameInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["game", "clip"]
    fps: float
    width: int
    height: int
    #: In playing order, on one continuous timeline: GoPro splits long recordings.
    files: list[SourceFile]

    @property
    def frames(self) -> int:
        return sum(f.frames for f in self.files)


def fingerprint(path: Path) -> str:
    """Identify a video by its size and its first and last MiB, without reading gigabytes."""
    size = path.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(_EDGE))
        f.seek(max(0, size - _EDGE))
        h.update(f.read(_EDGE))
    return h.hexdigest()[:32]


def data_root() -> Path:
    """SCOUT_DATA if set, else data/ in the current folder."""
    return Path(os.environ.get("SCOUT_DATA", "data"))


class Workspace:
    def __init__(self, root: Path, game_id: str):
        if not _ID.fullmatch(game_id):
            raise ScoutError(f"bad game id {game_id!r}: use lowercase letters, digits, - and _")
        self.dir = root / "games" / game_id
        self.id = game_id

    @classmethod
    def open(cls, root: Path, game_id: str) -> "Workspace":
        ws = cls(root, game_id)
        if not ws._info_path.exists():
            known = ", ".join(cls.ids(root)) or "none yet"
            raise ScoutError(f"no game {game_id!r} in {root}; known: {known}")
        return ws

    @staticmethod
    def ids(root: Path) -> list[str]:
        return sorted(p.parent.name for p in root.glob("games/*/game.json"))

    @property
    def _info_path(self) -> Path:
        return self.dir / "game.json"

    @property
    def info(self) -> GameInfo:
        return GameInfo.model_validate_json(self._info_path.read_text())

    def create(self, info: GameInfo) -> None:
        if self._info_path.exists():
            raise ScoutError(f"game {self.id!r} already exists")
        self.dir.mkdir(parents=True, exist_ok=True)
        self._info_path.write_text(info.model_dump_json(indent=2) + "\n")

    def videos(self) -> list[tuple[Path, int]]:
        """The source files in playing order, each with its number of frames, as `read_frames` takes them.

        Only the detect stage, rendering and frame extraction may need them.
        """
        # An absolute path replaces the folder.
        found = [(self.dir / f.path, f.frames) for f in self.info.files]
        for path, _ in found:
            if not path.exists():
                raise ScoutError(f"the source video of {self.id!r} isn't here: {path}")
        return found

    def require_one_file(self) -> None:
        """Refuse a game in several files, for what can't read them yet."""
        n = len(self.info.files)
        if n != 1:
            raise ScoutError(
                f"{self.id!r} is in {n} files; clips and label frames from several files "
                "aren't supported yet (task T102)"
            )

    def video(self) -> Path:
        """The only source file, for clips and label frames."""
        self.require_one_file()
        return self.videos()[0][0]

    @property
    def config_path(self) -> Path | None:
        path = self.dir / "config.yaml"
        return path if path.exists() else None

    @property
    def goals_path(self) -> Path:
        """Goal regions, written by `scout mark-goals`. Settings, like config.yaml, but owned by the tool."""
        return self.dir / "goals.yaml"

    @property
    def attacks_dir(self) -> Path:
        return self.dir / "attacks"

    @property
    def clip_draft_path(self) -> Path:
        """Suggested labels for the attack clips. Never treated as the truth."""
        return self.dir / "clip-draft.csv"

    @property
    def clip_labels_path(self) -> Path:
        """What a person said each attack clip shows, written by `scout review-clips`."""
        return self.dir / "clip-labels.csv"

    @property
    def runs_dir(self) -> Path:
        return self.dir / "runs"

    @property
    def frames_dir(self) -> Path:
        return self.dir / "frames"

    @property
    def labels_dir(self) -> Path:
        return self.dir / "labels"

    @property
    def corrections_path(self) -> Path:
        return self.dir / "corrections.jsonl"

    @property
    def benchmark_dir(self) -> Path:
        return self.dir / "benchmark"
