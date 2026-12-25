"""Score the possessions of a game's last run against a person's labels. Reads only; saves nothing."""

import json
from pathlib import Path

from scout_amador.core.errors import ScoutError
from scout_amador.evaluation.possession import read_players, read_possession, score_possession
from scout_amador.storage.workspace import Workspace

from .runner import MANIFEST, latest_runs
from .split import refuse_holdout
from .stage import read_table


def score_game(ws: Workspace, labels_path: Path, players_path: Path | None = None) -> dict:
    """The score by team, and by player if there is a list that says who each tracklet of the run is."""
    refuse_holdout(ws)
    info, runs = ws.info, latest_runs(ws)
    possessions = read_table(runs["possession"], "possessions")
    if "player_id" not in possessions.columns:
        raise ScoutError(f"the last run of {ws.id!r} is from an older version; use `scout run {ws.id}` again")
    names = json.loads((runs["teams"] / MANIFEST).read_text())["settings"]["teams"]["names"]
    labels = read_possession(labels_path, names, info.frames / info.fps)
    players = None
    if players_path is not None:
        players = read_players(players_path)
        tracklets = set(read_table(runs["teams"], "tracklet_teams")["tracklet_id"])
        _check_players(players_path, players, set(possessions["player_id"]), tracklets)
    return score_possession(possessions, labels, info.frames, info.fps, players)


def _check_players(path: Path, players: dict[int, str], holders: set[int], tracklets: set[int]) -> None:
    if unknown := sorted(players.keys() - tracklets):
        raise ScoutError(
            f"{path}: the last run has no tracklet {_join(unknown)}; is the list for another run?"
        )
    if missing := sorted(holders - players.keys()):
        raise ScoutError(
            f"{path} must say who every player with a possession is, by the number after P in the overlay; "
            f"missing: {_join(missing)}"
        )


def _join(numbers: list[int]) -> str:
    return ", ".join(map(str, numbers))
