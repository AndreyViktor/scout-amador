"""Score a game's attack clips against a list of its goals and shots. Reads only; saves nothing."""

from pathlib import Path

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.evaluation.attacks import match_clips, read_known
from scout_amador.storage.workspace import Workspace

from .clip_review import clip_rows
from .split import refuse_holdout


def score_attacks(ws: Workspace, path: Path, config: EngineConfig) -> dict:
    """The list's rows with the clip each one has, and how much there is to watch."""
    refuse_holdout(ws)
    info, listed = ws.info, ws.attacks_dir / "attacks.csv"
    if not listed.exists():
        raise ScoutError(f"no attack clips; run `scout attacks {ws.id}` first")
    length_s = info.frames / info.fps
    clips = clip_rows(listed, {"file", "start_s", "end_s"})
    return {
        "rows": match_clips(read_known(path, length_s), clips, config.scoring.near_s),
        "clips": len(clips),
        "watch_s": sum(c["end_s"] - c["start_s"] for c in clips),
        "length_s": length_s,
    }
