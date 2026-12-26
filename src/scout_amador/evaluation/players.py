"""Score tracklets and linked players against the list of who is who. Definitions: docs/evaluation.md."""

import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby, pairwise
from pathlib import Path
from typing import Annotated

import numpy as np
import polars as pl
from pydantic import BaseModel, Field, StrictInt, StrictStr, ValidationError, field_validator
from scipy.optimize import linear_sum_assignment

from scout_amador.core.errors import ScoutError

#: Who each tracklet is, as (first frame, name). None is a person nobody could name.
Who = Mapping[int, list[tuple[int, str | None]]]

_UNKNOWN = ("", "?")
_BOX = ["x1", "y1", "x2", "y2"]
#: Times are floats, so a stretch of exactly the limit may come out a hair shorter.
_TIME_TOLERANCE_S = 1e-6

_NUMBER = r"^(0|[1-9][0-9]*)$"
_Number = Annotated[str, Field(pattern=_NUMBER)]
_Entry = tuple[Annotated[StrictInt, Field(ge=0)], StrictStr]


class _List(BaseModel):
    names: dict[_Number, Annotated[list[_Entry], Field(min_length=1)]] = Field(min_length=1)

    @field_validator("names")
    @classmethod
    def _in_order(cls, names: dict[str, list[_Entry]]) -> dict[str, list[_Entry]]:
        for tracklet, entries in names.items():
            if any(b[0] <= a[0] for a, b in pairwise(entries)):
                raise ValueError(f"the first frames of tracklet {tracklet} must go up")
        return names


def read_who(path: Path) -> dict[int, list[tuple[int, str | None]]]:
    """The `names` of a players.json: for each tracklet, who it is from which frame on."""
    try:
        names = _List.model_validate_json(path.read_bytes()).names
    except OSError as e:
        raise ScoutError(f"cannot read the list of who is who {path}: {e}") from e
    except ValidationError as e:
        # Without the values, and without the cause: they can hold people's names.
        # A wrong key gives several errors, which all read the same.
        problems = dict.fromkeys(_problem(p["loc"], p["msg"]) for p in e.errors(include_input=False))
        raise ScoutError(f"{path} isn't a list of who is who: {'; '.join(problems)}") from None
    return {
        int(tracklet): [(first, _name(name)) for first, name in entries]
        for tracklet, entries in names.items()
    }


def _problem(loc: tuple[int | str, ...], message: str) -> str:
    # Errors about the values under a key have it in their place too, and a wrong key can be a name.
    if len(loc) > 1 and not re.fullmatch(_NUMBER, str(loc[1])):
        return "names: a tracklet must be a whole number, such as 12"
    return f"{'.'.join(map(str, loc)) or 'file'}: {message}"


def _name(text: str) -> str | None:
    name = text.strip().lower()
    return None if name in _UNKNOWN else name


def fits(who: Who, tracklets: pl.DataFrame) -> bool:
    """Whether the list can be about this run: its tracklets start, and change person, on frames they have."""
    frames: dict[int, set[int]] = {}
    for tracklet, frame in tracklets.select("tracklet_id", "frame").iter_rows():
        frames.setdefault(tracklet, set()).add(frame)
    return all(
        t in frames and entries[0][0] == min(frames[t]) and all(first in frames[t] for first, _ in entries)
        for t, entries in who.items()
    )


@dataclass(frozen=True)
class _Stretch:
    """Consecutive boxes of one tracklet with the same name, or with none."""

    name: str | None
    start_s: float
    end_s: float  # time of the last box


def score_players(
    tracklets: pl.DataFrame,
    players: Mapping[int, int],
    listed: pl.DataFrame,
    who: Who,
    fps: float,
    same_box_iou: float,
    min_stretch_s: float,
    cuts: Sequence[tuple[int, int]] | None = None,
) -> dict:
    """Tracklets and players per person, changes of person in a tracklet, and right and wrong joins and cuts.

    `players` gives the player number of each tracklet of the run. `listed` is the tracklets table of the run
    that `who` was written for. The two runs are compared by their boxes only, never by tracklet number.
    `cuts` has the two tracklets of each cut, the earlier first. None means that the run cut nothing up.
    """
    tracklets = tracklets.sort("tracklet_id", "frame")
    truth = [
        _name_at(who.get(t, []), frame) for t, frame in listed.select("tracklet_id", "frame").iter_rows()
    ]
    pairs = _same_boxes(tracklets, listed, same_box_iou)
    names = [None if i is None else truth[i] for i in pairs]
    to_find, found = (sum(n is not None for n in found) for found in (truth, names))

    boxes = zip(tracklets["tracklet_id"], tracklets["time_s"], names, strict=True)
    stretches = {
        t: _stretches([(time_s, name) for _, time_s, name in rows], 1 / fps, min_stretch_s)
        for t, rows in groupby(boxes, key=lambda b: b[0])
    }
    people = {(s.name, t) for t, all_of_it in stretches.items() for s in all_of_it if s.name is not None}
    n_people = len({name for name, _ in people})
    spans = _spans(tracklets)
    joins, wrong_joins = _joins(stretches, spans, players)
    judged_cuts, wrong_cuts = (None, []) if cuts is None else _cuts(stretches, spans, cuts)
    return {
        "people_listed": len({name for entries in who.values() for _, name in entries} - {None}),
        "people": n_people,
        "tracklets": len(stretches),
        "players": len({players[t] for t in stretches}),
        "tracklets_per_person": _ratio(len(people), n_people),
        "players_per_person": _ratio(len({(name, players[t]) for name, t in people}), n_people),
        "list_found": _ratio(found, to_find),
        "named": _ratio(found, len(names)),
        "changes": _changes(stretches),
        "joins": joins,
        "wrong_joins": wrong_joins,
        "cuts": judged_cuts,
        "wrong_cuts": wrong_cuts,
    }


def _ratio(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def _name_at(entries: list[tuple[int, str | None]], frame: int) -> str | None:
    i = bisect_right(entries, frame, key=lambda e: e[0])
    return entries[i - 1][1] if i else None


def _same_boxes(run: pl.DataFrame, listed: pl.DataFrame, min_iou: float) -> list[int | None]:
    """For each row of `run`, the row of `listed` that is the same box, if any. Each is used once."""
    a, b = (df.select(_BOX).to_numpy().astype(float) for df in (run, listed))
    rows_a, rows_b = _rows_by_frame(run), _rows_by_frame(listed)
    out: list[int | None] = [None] * len(run)
    for frame in rows_a.keys() & rows_b.keys():
        i, j = rows_a[frame], rows_b[frame]
        iou = _iou(a[i], b[j])
        iou[iou < min_iou] = 0
        for r, c in zip(*linear_sum_assignment(iou, maximize=True), strict=True):
            if iou[r, c] > 0:
                out[i[r]] = j[c]
    return out


def _rows_by_frame(df: pl.DataFrame) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for row, frame in enumerate(df["frame"]):
        out.setdefault(frame, []).append(row)
    return out


def _iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Shared area over joint area, of every box of a with every box of b."""
    low, high = np.maximum(a[:, None, :2], b[None, :, :2]), np.minimum(a[:, None, 2:], b[None, :, 2:])
    shared = np.clip(high - low, 0, None).prod(axis=2)
    area_a, area_b = ((x[:, 2:] - x[:, :2]).prod(axis=1) for x in (a, b))
    joint = area_a[:, None] + area_b[None] - shared
    return np.divide(shared, joint, out=np.zeros_like(shared), where=joint > 0)


def _stretches(boxes: list[tuple[float, str | None]], frame_s: float, min_s: float) -> list[_Stretch]:
    """Who a tracklet is over time, without the stretches too short to believe.

    If every named stretch is short, the longest stays, so the tracklet still counts for one person.
    """

    def long(s: _Stretch) -> bool:
        return s.end_s - s.start_s + frame_s >= min_s - _TIME_TOLERANCE_S

    found = _merge([_Stretch(name, time_s, time_s) for time_s, name in boxes])
    # Short holes go first, so they don't split a person's stretch into pieces that are too short.
    found = _merge([s for s in found if s.name is not None or long(s)] or found)
    named = [s for s in found if s.name is not None]
    if named and not any(map(long, named)):
        longest = max(named, key=lambda s: s.end_s - s.start_s)
        return [s for s in found if s is longest or (s.name is None and long(s))]
    return _merge([s for s in found if long(s)] or found)


def _merge(stretches: list[_Stretch]) -> list[_Stretch]:
    """Neighbours with the same name become one."""
    out: list[_Stretch] = []
    for s in stretches:
        if out and out[-1].name == s.name:
            out[-1] = _Stretch(s.name, out[-1].start_s, s.end_s)
        else:
            out.append(s)
    return out


def _changes(stretches: Mapping[int, list[_Stretch]]) -> list[dict]:
    """Where a tracklet goes from one person to another, also with a stretch of nobody between them."""
    out = []
    for tracklet, all_of_it in stretches.items():
        named = [s for s in all_of_it if s.name is not None]
        out += [
            {"tracklet": tracklet, "time_s": after.start_s}
            for before, after in pairwise(named)
            if before.name != after.name
        ]
    return out


def _spans(tracklets: pl.DataFrame) -> dict[int, tuple[float, float]]:
    """Time of the first and last box of each tracklet."""
    ends = tracklets.group_by("tracklet_id").agg(start=pl.col("time_s").min(), end=pl.col("time_s").max())
    return {t: (start, end) for t, start, end in ends.iter_rows()}


def _same_person(stretches: Mapping[int, list[_Stretch]], before: int, after: int) -> bool | None:
    """Whether one tracklet ends and the next starts with the same person. None if either isn't known."""
    old, new = stretches[before][-1].name, stretches[after][0].name
    return None if old is None or new is None else old == new


def _joins(
    stretches: Mapping[int, list[_Stretch]],
    spans: Mapping[int, tuple[float, float]],
    players: Mapping[int, int],
) -> tuple[dict[str, int], list[dict]]:
    """Each two consecutive tracklets of one player: the same person at the edge, or not, or not known."""
    pieces: dict[int, list[int]] = {}
    for tracklet in sorted(stretches, key=lambda t: (spans[t][0], t)):
        pieces.setdefault(players[tracklet], []).append(tracklet)
    count: Counter[str] = Counter()
    wrong = []
    for before, after in (pair for chain in pieces.values() for pair in pairwise(chain)):
        same = _same_person(stretches, before, after)
        if same is None:
            count["unjudged"] += 1
        elif same:
            count["right"] += 1
        else:
            count["wrong"] += 1
            wrong.append(
                {
                    "from_tracklet": before,
                    "to_tracklet": after,
                    "end_s": spans[before][1],
                    "start_s": spans[after][0],
                }
            )
    return {k: count[k] for k in ("right", "wrong", "unjudged")}, wrong


def _cuts(
    stretches: Mapping[int, list[_Stretch]],
    spans: Mapping[int, tuple[float, float]],
    cuts: Sequence[tuple[int, int]],
) -> tuple[dict[str, int], list[dict]]:
    """Each cut: right if someone else comes after it, wrong if it is the same person, or not known."""
    count: Counter[str] = Counter()
    wrong = []
    for before, after in cuts:
        same = _same_person(stretches, before, after)
        count["unjudged" if same is None else "wrong" if same else "right"] += 1
        if same:
            wrong.append({"from_tracklet": before, "to_tracklet": after, "time_s": spans[after][0]})
    return {k: count[k] for k in ("right", "wrong", "unjudged")}, wrong
