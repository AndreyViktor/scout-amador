"""Score the engine's possessions against labels written by a person. Definitions: docs/evaluation.md."""

import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import numpy as np
import polars as pl

from scout_amador.core.types import UNCERTAIN

from .listing import read_rows

#: The team of a stretch the person can't judge.
UNSURE = "unsure"
_NOBODY = ""
_SECONDS = re.compile(r"[0-9]+(\.[0-9]+)?")


def read_possession(path: Path, teams: Sequence[str], length_s: float) -> list[dict]:
    """The labels' rows: `start_s`, `end_s` (excluded), `team` and `player`, None if it wasn't given."""
    team_of = {name.lower(): name for name in (*teams, UNSURE)}
    last_end = 0.0

    def parse(row: dict[str, str]) -> dict:
        nonlocal last_end
        start, end, team, player = _values(row, "start_s", "end_s", "team", "player")
        start_s, end_s = _seconds(start), _seconds(end)
        if end_s <= start_s:
            raise ValueError(f"the end {end} must be after the start {start}")
        if end_s > length_s:
            raise ValueError(f"the end {end} is after the end of the video, {length_s:.3f} s long")
        if start_s < last_end:
            raise ValueError(f"the start {start} is before the end of the row above, {last_end:g}")
        if team.lower() not in team_of:
            raise ValueError(f"the team {team!r} isn't one of: {', '.join(team_of.values())}")
        last_end = end_s
        return {
            "start_s": start_s,
            "end_s": end_s,
            "team": team_of[team.lower()],
            "player": player.lower() or None,
        }

    return read_rows(path, ("start_s", "end_s", "team", "player"), parse, "possessions")


def read_players(path: Path) -> dict[int, str]:
    """Who each tracklet of one run is, by its number."""
    players: dict[int, str] = {}

    def parse(row: dict[str, str]) -> None:
        number, player = _values(row, "tracklet", "player")
        if not re.fullmatch("[0-9]+", number):
            raise ValueError(f"the tracklet {number!r} must be a whole number, such as 12")
        if not player:
            raise ValueError(f"tracklet {number} has no player")
        if int(number) in players:
            raise ValueError(f"tracklet {number} is already on the list")
        players[int(number)] = player.lower()

    read_rows(path, ("tracklet", "player"), parse, "players")
    return players


def _values(row: dict[str, str], *columns: str) -> list[str]:
    missing = [c for c in columns if c not in row]
    if missing:
        raise ValueError(f"no value for {', '.join(missing)}: the line has too few columns")
    return [row[c].strip() for c in columns]


def _seconds(text: str) -> float:
    if not _SECONDS.fullmatch(text):
        raise ValueError(f"the time {text!r} must be in seconds, such as 12.4")
    return float(text)


def score_possession(
    possessions: pl.DataFrame,
    labels: list[dict],
    frames: int,
    fps: float,
    players: Mapping[int, str] | None = None,
) -> dict:
    """Seconds labelled, reported and right, with recall and precision, by team and by player.

    `players` says who each player number with a possession is. Without it, `players` in the result is None.
    """
    # Divided by NumPy, as the saved time_s was: polars can differ in the last digit and lose an edge frame.
    times = np.arange(frames) / fps
    rows = possessions.to_dicts()

    def labelled(names: Iterable[str]) -> np.ndarray:
        return _by_frame(times, labels, names, "left")

    def reported(names: Iterable[str]) -> np.ndarray:
        # The engine's end_s is the last frame held, so that frame counts.
        return _by_frame(times, rows, names, "right")

    teams = labelled(r["team"] for r in labels)
    sure = teams != UNSURE
    given = reported(_NOBODY if r["team"] == UNCERTAIN else r["team"] for r in rows)
    score = {"teams": _score(teams[sure], given[sure], fps), "players": None}
    if players is not None:
        who = labelled(r["player"] or _NOBODY for r in labels)
        # Someone has the ball, but the label doesn't say who.
        judged = sure & ((teams == _NOBODY) | (who != _NOBODY))
        given = reported(players[r["player_id"]] for r in rows)
        score["players"] = _score(who[judged], given[judged], fps)
    return score


def _by_frame(times: np.ndarray, rows: list[dict], names: Iterable[str], end_side: str) -> np.ndarray:
    """The name in each frame, from the rows' stretches of time."""
    out = np.full(len(times), _NOBODY, dtype=object)
    for row, name in zip(rows, names, strict=True):
        start = np.searchsorted(times, row["start_s"], "left")
        out[start : np.searchsorted(times, row["end_s"], end_side)] = name
    return out


def _score(truth: np.ndarray, given: np.ndarray, fps: float) -> dict:
    def count(labelled: np.ndarray, reported: np.ndarray) -> dict:
        n, m = int(labelled.sum()), int(reported.sum())
        right = int((labelled & reported & (truth == given)).sum())
        return {
            "labelled_s": n / fps,
            "reported_s": m / fps,
            "right_s": right / fps,
            "recall": right / n if n else None,
            "precision": right / m if m else None,
        }

    names = sorted({*truth, *given} - {_NOBODY})
    each = [{"name": name, **count(truth == name, given == name)} for name in names]
    return {**count(truth != _NOBODY, given != _NOBODY), "each": each}
