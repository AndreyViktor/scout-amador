"""Applies what a person corrected over the tables of the current run (ADR-020)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
import polars as pl

from scout_amador.core.schemas import table
from scout_amador.core.types import UNCERTAIN, State
from scout_amador.events.possession import BallVisibility
from scout_amador.review.corrections import (
    UNKNOWN,
    Event,
    EventCorrection,
    Place,
    ReviewedEvent,
    TeamCorrection,
)

#: Times this close are the same moment. Less than half a frame at 60 fps.
SAME_TIME_S = 0.005


def tracklet_at(tracklets: pl.DataFrame, frames: pl.DataFrame, place: Place) -> int | None:
    """The tracklet whose box holds the point, at the analysed frame nearest in time, or None.

    Of several boxes, the one whose centre is nearest wins.
    """
    times = frames["time_s"].to_numpy()
    if not len(times) or not times.min() - SAME_TIME_S <= place.time_s <= times.max() + SAME_TIME_S:
        return None
    frame = frames["frame"][int(np.abs(times - place.time_s).argmin())]
    dx, dy = (pl.col("x1") + pl.col("x2")) / 2 - place.x, (pl.col("y1") + pl.col("y2")) / 2 - place.y
    holding = tracklets.filter(
        pl.col("frame") == frame,
        pl.col("x1") <= place.x,
        pl.col("x2") >= place.x,
        pl.col("y1") <= place.y,
        pl.col("y2") >= place.y,
    ).sort(dx**2 + dy**2, "tracklet_id")
    return None if holding.is_empty() else holding["tracklet_id"][0]


def correct_teams(
    teams: pl.DataFrame,
    corrections: Sequence[TeamCorrection],
    tracklets: pl.DataFrame,
    frames: pl.DataFrame,
) -> tuple[pl.DataFrame, int]:
    """`tracklet_teams` with the corrections applied in order, and how many found nobody at their place."""
    said: dict[int, str] = {}
    unplaced = 0
    for c in corrections:
        tracklet = tracklet_at(tracklets, frames, c)
        if tracklet is None:
            unplaced += 1
        else:
            said[tracklet] = c.after
    rows = teams.to_dicts()
    for row in rows:
        team = said.get(row["tracklet_id"])
        if team is not None:
            state = State.UNAVAILABLE if team == UNCERTAIN else State.REVIEWED
            row.update(team=team, votes=None, basis="person", state=state.value)
    return table("tracklet_teams", rows), unplaced


@dataclass(frozen=True)
class Answer:
    """What stands about one event, after every line about it."""

    #: The event as it was before each of those lines.
    befores: tuple[Event, ...]
    #: None if it is no event, and UNKNOWN if the person couldn't tell.
    after: ReviewedEvent | Literal["unknown"] | None

    def is_about(self, event: Event) -> bool:
        return any(_same_times(event, e) for e in (*self.befores, self.after) if isinstance(e, Event))


def _same_times(a: Event, b: Event) -> bool:
    return (
        abs(a.from_.time_s - b.from_.time_s) <= SAME_TIME_S and abs(a.to.time_s - b.to.time_s) <= SAME_TIME_S
    )


def standing_answers(corrections: Sequence[EventCorrection]) -> list[Answer]:
    """The last answer about each event. Two events are the same when both of their times match."""
    answers: list[Answer] = []
    for c in corrections:
        about = [e for e in (c.before, c.after) if isinstance(e, Event)]
        earlier = [a for a in answers if any(a.is_about(e) for e in about)]
        answers = [a for a in answers if a not in earlier]
        answers.append(Answer((*(b for a in earlier for b in a.befores), c.before), c.after))
    return answers


def correct_events(
    candidates: pl.DataFrame,
    corrections: Sequence[EventCorrection],
    tracklets: pl.DataFrame,
    player_of: Mapping[int, int],
    by_frame: pl.DataFrame,
) -> tuple[pl.DataFrame, int]:
    """`events` with a person's answers in place of the candidates they answer.

    Also how many answers have a person whom nobody's track matches in this run.
    """

    def players(event: Event) -> tuple[int | None, int | None]:
        found = (tracklet_at(tracklets, by_frame, side) for side in (event.from_, event.to))
        a, b = (None if t is None else player_of[t] for t in found)
        return a, b

    visibility = BallVisibility(by_frame)
    # "I don't know" takes back an earlier answer, and leaves the candidate as it is.
    answers = [a for a in standing_answers(corrections) if a.after != UNKNOWN]
    rows, unplaced = [], 0
    for answer in answers:
        event = answer.after
        pair = players(event or answer.befores[-1])
        unplaced += None in pair
        if event:
            start, end = event.from_.time_s, event.to.time_s
            rows.append(
                {
                    "time_s": start,
                    "type": event.type,
                    "from_player": pair[0],
                    "from_team": event.from_.team,
                    "to_player": pair[1],
                    "to_team": event.to.team,
                    "gap_s": end - start,
                    "ball_visible_in_gap": visibility.between(start, end),
                    "confidence": "high",
                    "flags": "",
                    "state": State.REVIEWED.value,
                }
            )

    accepted = [a.after for a in answers if a.after]
    asked = [(b, players(b)) for a in answers for b in a.befores]

    def answered(candidate: dict) -> bool:
        pair = (candidate["from_player"], candidate["to_player"])
        return any(_overlap(candidate, e) for e in accepted) or any(
            pair == people and _overlap(candidate, e) for e, people in asked
        )

    kept = [c for c in candidates.iter_rows(named=True) if not answered(c)]
    return table("events", kept + rows).sort("time_s", maintain_order=True), unplaced


def _overlap(candidate: dict, event: Event) -> bool:
    """Whether they share any time. Only touching doesn't count."""
    start, end = candidate["time_s"], candidate["time_s"] + candidate["gap_s"]
    return min(end, event.to.time_s) - max(start, event.from_.time_s) > SAME_TIME_S
