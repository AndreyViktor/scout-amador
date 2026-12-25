"""The game registry, data/registry.json: every game in incoming/, its files, and its place in the split.

Layout: docs/data-model.md. Why the places are chosen this way: ADR-023.
"""

import hashlib
import re
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from scout_amador.core.config import SplitConfig
from scout_amador.core.errors import ScoutError

from .workspace import fingerprint

Place = Literal["train", "tune", "holdout"]

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_GOPRO = re.compile(r"GO(PR|\d{2})(\d{4})\.MP4", re.ASCII | re.IGNORECASE)


class GameFile(BaseModel):
    """One video file. The path is inside the data folder."""

    model_config = ConfigDict(extra="forbid")

    path: str
    fingerprint: str


class RegisteredGame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The date of the game, as its folder in incoming/ is called.
    id: str
    place: Place
    #: In playing order.
    files: list[GameFile]


class Registry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    games: list[RegisteredGame]

    @model_validator(mode="after")
    def _one_place_each(self) -> "Registry":
        ids = [g.id for g in self.games]
        if twice := sorted({i for i in ids if ids.count(i) > 1}):
            raise ValueError(f"listed twice: {', '.join(twice)}")
        return self

    @staticmethod
    def path(root: Path) -> Path:
        return root / "registry.json"

    @classmethod
    def load(cls, root: Path) -> "Registry | None":
        """The saved registry, or None if there isn't one. One that can't be read is never taken for none."""
        path = cls.path(root)
        try:
            return cls.model_validate_json(path.read_bytes())
        except FileNotFoundError:
            return None
        except (OSError, ValidationError) as e:
            raise ScoutError(f"cannot read the game registry {path}: {e}") from e

    def save(self, root: Path) -> None:
        path = self.path(root)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(self.model_dump_json(indent=2) + "\n")
        tmp.replace(path)


def playing_order(name: str) -> tuple[int, int] | None:
    """Sorts a GoPro's files: GOPRnnnn, GO01nnnn, GO02nnnn and so on. None for any other name."""
    match = _GOPRO.fullmatch(name)
    if match is None:
        return None
    part, recording = match.groups()
    return int(recording), 0 if part.upper() == "PR" else int(part)


def find_games(root: Path) -> tuple[dict[str, list[GameFile]], list[str]]:
    """The games in incoming/<date>/ with their files in playing order, and the folders that hold none."""
    incoming = root / "incoming"
    if not incoming.is_dir():
        raise ScoutError(f"no folder {incoming}; put each game's videos in incoming/<date>/")
    games: dict[str, list[GameFile]] = {}
    skipped = []
    for folder in sorted(p for p in incoming.iterdir() if p.is_dir() and not p.name.startswith(".")):
        videos = _videos(folder) if _is_date(folder.name) else []
        if not videos:
            skipped.append(folder.name)
            continue
        try:
            games[folder.name] = [
                GameFile(path=v.relative_to(root).as_posix(), fingerprint=fingerprint(v)) for v in videos
            ]
        except OSError as e:
            raise ScoutError(f"cannot read a video of {folder.name}: {e}") from e
    return games, skipped


def _is_date(name: str) -> bool:
    if not _DATE.fullmatch(name):
        return False
    try:
        date.fromisoformat(name)
    except ValueError:
        return False
    return True


def _videos(folder: Path) -> list[Path]:
    found = [p for p in folder.iterdir() if p.suffix.lower() == ".mp4" and p.name[0] != "." and p.is_file()]
    if len(found) < 2:
        return found
    if odd := sorted(p.name for p in found if playing_order(p.name) is None):
        raise ScoutError(
            f"can't tell the playing order of {folder.name}: {', '.join(odd)} isn't named as a GoPro does, "
            "GOPRnnnn.MP4 and then GO01nnnn.MP4"
        )
    return sorted(found, key=lambda p: playing_order(p.name))


def choose_places(ids: Iterable[str], saved: Mapping[str, Place], config: SplitConfig) -> dict[str, Place]:
    """The place of every game. Saved ones stay, and the others follow from the hash of their id only."""
    if used := sorted(i for i in config.never_holdout if saved.get(i) == "holdout"):
        raise ScoutError(f"{', '.join(used)} is saved as holdout, but split.never_holdout lists it")
    places = dict(saved)
    new = sorted(set(ids) - set(saved), key=lambda i: hashlib.sha256(i.encode()).hexdigest())

    def fill(place: Place, size: int, allowed: list[str]) -> None:
        free = max(0, size - list(places.values()).count(place))
        places.update(dict.fromkeys(allowed[:free], place))

    fill("holdout", config.holdout, [i for i in new if i not in config.never_holdout])
    fill("tune", config.tune, [i for i in new if i not in places])
    places.update({i: "train" for i in new if i not in places})

    count = list(places.values()).count
    if count("holdout") < config.holdout or count("tune") < config.tune or not count("train"):
        raise ScoutError(
            f"too few games to split: {len(places)}, for {config.holdout} holdout, {config.tune} tune "
            "and at least 1 train. Those in split.never_holdout can't be holdout"
        )
    return places
