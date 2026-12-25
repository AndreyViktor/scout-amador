"""Score the tracking and linking of a game's last run against the list of who is who. Saves nothing."""

from pathlib import Path

import polars as pl

from scout_amador.core.config import EngineConfig
from scout_amador.core.errors import ScoutError
from scout_amador.evaluation.players import Who, fits, read_who, score_players
from scout_amador.storage.workspace import Workspace

from .runner import MANIFEST, latest_runs
from .split import refuse_holdout
from .stage import read_table


def score_run(ws: Workspace, config: EngineConfig) -> dict:
    """The score of the last run, and in `own_run` whether the list was made on that same run."""
    refuse_holdout(ws)
    runs = latest_runs(ws)
    if "linking" not in runs:
        raise ScoutError(f"the last run of {ws.id!r} is from before linking; use `scout run {ws.id}` again")
    path = ws.labels_dir / "players.json"
    who = read_who(path)
    # A run from before the `cuts` stage is scored as tracking left it.
    tracklets = read_table(runs["cuts" if "cuts" in runs else "players"], "tracklets")
    cuts = None
    if "cuts" in runs:
        cuts = list(read_table(runs["cuts"], "cuts").select("from_tracklet", "to_tracklet").iter_rows())
    players = dict(
        read_table(runs["linking"], "tracklet_players").select("tracklet_id", "player_id").iter_rows()
    )
    found = _list_runs(ws, path, who)
    own_run = runs["players"] in found
    # The list's numbers are those from before any cut.
    listed = found[runs["players"]] if own_run else next(iter(found.values()))
    c = config.scoring
    score = score_players(tracklets, players, listed, who, ws.info.fps, c.same_box_iou, c.min_stretch_s, cuts)
    return {"own_run": own_run, **score}


def _list_runs(ws: Workspace, path: Path, who: Who) -> dict[Path, pl.DataFrame]:
    """The saved runs that the list can be about. The list doesn't say which, so its frames have to."""
    folders = sorted(m.parent for m in ws.runs_dir.glob(f"players/*/{MANIFEST}"))
    tables = {folder: read_table(folder, "tracklets") for folder in folders}
    found = {folder: df for folder, df in tables.items() if fits(who, df)}
    if not found:
        raise ScoutError(
            f"{path} fits no saved run of {ws.id!r}. If its run was removed, make it again with "
            f"`scout run {ws.id}` and the settings it had"
        )
    first, *others = (_listed_rows(df, who) for df in found.values())
    if not all(first.equals(other) for other in others):
        names = ", ".join(f"players/{folder.name}" for folder in found)
        raise ScoutError(
            f"{path} fits several saved runs of {ws.id!r} that differ: {names}. "
            "Move the folders it wasn't made on out of runs/"
        )
    return found


def _listed_rows(tracklets: pl.DataFrame, who: Who) -> pl.DataFrame:
    return tracklets.filter(pl.col("tracklet_id").is_in(list(who))).sort("tracklet_id", "frame")
