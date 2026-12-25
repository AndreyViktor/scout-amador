"""Prepare the doubts of a game's last run for the page that reviews them (ADR-025)."""

import math
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import polars as pl

from scout_amador.core.config import EngineConfig, ReviewPageConfig
from scout_amador.core.errors import ScoutError
from scout_amador.core.types import UNCERTAIN
from scout_amador.review import corrections
from scout_amador.review.corrections import (
    DOUBT,
    EVENT,
    NO,
    TEAM,
    UNKNOWN,
    YES,
    DoubtCorrection,
    Event,
    Place,
)
from scout_amador.review.doubt_review.server import DoubtSession
from scout_amador.review.doubt_review.teams import KnownTeams
from scout_amador.storage.workspace import Workspace

from .corrections import SAME_TIME_S, Answer, standing_answers, tracklet_at
from .overlay import render_overlay
from .runner import latest_runs
from .stage import read_table

#: Places this close, in pixels, are the same. The log keeps them exactly, so this only absorbs rounding.
SAME_PLACE_PX = 1.0


def frame_parts(
    time_s: float, end_s: float, fps: float, frames: int, c: ReviewPageConfig
) -> list[tuple[int, int]]:
    """The frames to play for a doubt, as (first, stop) of equal parts of at most about part_s.

    From before_s before the doubt to after_s after its last frame, without leaving the game.
    """
    first = max(0, round((time_s - c.before_s) * fps))
    stop = min(frames, round((end_s + c.after_s) * fps) + 1)
    length = stop - first
    n = min(length, max(1, math.ceil(length / fps / c.part_s)))
    return [(first + length * i // n, first + length * (i + 1) // n) for i in range(n)]


class _Run:
    """The tables of the last run that say who the people in a doubt are, and where."""

    def __init__(self, folders: dict[str, Path]):
        self.tracklets = read_table(folders["cuts"], "tracklets").sort("frame")
        self.by_frame = read_table(folders["possession"], "possession_frames")
        self.queue = read_table(folders["review"], "review_queue")
        self.events = read_table(folders["events"], "events")
        self.team_of = _pairs(read_table(folders["teams"], "tracklet_teams"), "team")
        self.player_of = _pairs(read_table(folders["linking"], "tracklet_players"), "player_id")

    def player_at(self, place: Place) -> int | None:
        tracklet = tracklet_at(self.tracklets, self.by_frame, place)
        return None if tracklet is None else self.player_of[tracklet]

    def teams(self, doubts: Sequence[dict], said: Sequence[corrections.TeamCorrection]) -> KnownTeams:
        """What is known of each tracklet's team. What a person said comes first, applied or not."""
        teams = KnownTeams(self.player_of, {t: v for t, v in self.team_of.items() if v != UNCERTAIN})
        for d in doubts:
            if d.get("said"):  # the teams that a yes kept have no `team` line
                for person, team in zip(d["people"], d["said"], strict=True):
                    teams.say(person["tracklet"], team)
        for c in said:
            tracklet = tracklet_at(self.tracklets, self.by_frame, c)
            if tracklet is not None:
                teams.say(tracklet, c.after)
        return teams

    def holder(self, time_s: float) -> tuple[int, dict]:
        """The tracklet with the ball at that time, and where it is."""
        nearest = int(np.abs(self.by_frame["time_s"].to_numpy() - time_s).argmin())
        frame, tracklet = self.by_frame.select("frame", "tracklet_id").row(nearest)
        box = self.tracklets.filter(frame=frame, tracklet_id=tracklet).row(0, named=True)
        return tracklet, _centre(box)

    def end_of(self, tracklet: int, row: int) -> dict:
        """Where a tracklet is in its first box (row 0) or its last (row -1)."""
        return _centre(self.tracklets.filter(tracklet_id=tracklet).row(row, named=True))


def _pairs(df: pl.DataFrame, column: str) -> dict:
    return dict(df.select("tracklet_id", column).iter_rows())


def _centre(box: dict) -> dict:
    x, y = (box["x1"] + box["x2"]) / 2, (box["y1"] + box["y2"]) / 2
    return {"time_s": box["time_s"], "x": x, "y": y}


def _event_doubts(run: _Run) -> dict[tuple, dict]:
    """The people and the event behind each `event` row, by the row's times and people."""
    found = {}
    for e in run.events.filter(confidence="low").iter_rows(named=True):
        a, b, end = e["from_player"], e["to_player"], e["time_s"] + e["gap_s"]
        tracklets, places = zip(run.holder(e["time_s"]), run.holder(end), strict=True)
        found[e["time_s"], end, f"P{a}->P{b}"] = {
            "question": f"Did the ball go from P{a} to P{b}?",
            "people": [
                {"name": f"P{p}", "player": p, "tracklet": t, "place": place}
                for p, t, place in zip((a, b), tracklets, places, strict=True)
            ],
            "before": {
                "type": e["type"],
                "from": {**places[0], "team": e["from_team"]},
                "to": {**places[1], "team": e["to_team"]},
            },
            "marked": {t for t, p in run.player_of.items() if p in (a, b)},
        }
    return found


def _other_doubt(run: _Run, kind: str, tracklets: str) -> dict:
    if kind == "ball_gap":
        return {"question": "Is there play while the ball isn't seen?", "people": [], "marked": set()}
    ids = [int(t) for t in tracklets.split("->")]
    if kind == "id_switch":
        question = f"Are #{ids[0]} and #{ids[1]} the same person?"
        places = [run.end_of(ids[0], -1), run.end_of(ids[1], 0)]
    else:
        question, places = f"Is #{ids[0]} one of the players?", [run.end_of(ids[0], 0)]
    people = [{"name": f"#{t}", "place": place} for t, place in zip(ids, places, strict=True)]
    return {"question": question, "people": people, "marked": set(ids)}


def _answer_to_event(doubt: dict, answers: Sequence[Answer], run: _Run) -> tuple[str | None, list | None]:
    """What was already said about an event, and the two teams if it was a yes.

    An answer about two other people at the same times, in an earlier run, isn't one about this event.
    """
    event = Event.model_validate(doubt["before"])
    pair = [p["player"] for p in doubt["people"]]

    def same_people(e: Event) -> bool:
        return [run.player_at(e.from_), run.player_at(e.to)] == pair

    for a in reversed(answers):
        if a.is_about(event) and any(map(same_people, a.befores)):
            if isinstance(a.after, Event):
                return YES, [a.after.from_.team, a.after.to.team]
            return (UNKNOWN if a.after == UNKNOWN else NO), None
    return None, None


def _answer_to_other(doubt: dict, said: Sequence[DoubtCorrection]) -> str | None:
    def same(c: DoubtCorrection) -> bool:
        places = [p["place"] for p in doubt["people"]]
        return (
            c.doubt == doubt["kind"]
            and abs(c.time_s - doubt["time_s"]) <= SAME_TIME_S
            and abs(c.end_s - doubt["end_s"]) <= SAME_TIME_S
            and all(
                abs(a.time_s - b["time_s"]) <= SAME_TIME_S
                and math.dist((a.x, a.y), (b["x"], b["y"])) <= SAME_PLACE_PX
                for a, b in zip(c.people, places, strict=True)
            )
        )

    return next((c.after for c in reversed(said) if same(c)), None)


def open_doubts(ws: Workspace, config: EngineConfig, folder: Path) -> DoubtSession:
    """The review queue of the last run, with what was already answered. Clips are made in `folder`."""
    folders, names = latest_runs(ws), config.teams.names
    again = f"use `scout run {ws.id}` again"
    if "cuts" not in folders:
        raise ScoutError(f"the last run of {ws.id!r} is from before the cuts stage; {again}")
    ws.videos()  # refuses a game whose video isn't here
    log = corrections.read(ws.corrections_path)
    of_kind = {k: [line for line in log if line.get("kind") == k] for k in (EVENT, TEAM, DOUBT)}
    answers = standing_answers(corrections.read_events(of_kind[EVENT], names))
    said_teams = corrections.read_teams(of_kind[TEAM], names)
    said_others = corrections.read_doubts(of_kind[DOUBT])

    run = _Run(folders)
    # An answer with a team that the settings don't have would stop the next run.
    if unknown := sorted(set(run.team_of.values()) - {*names, UNCERTAIN}):
        raise ScoutError(f"the last run of {ws.id!r} has other teams ({', '.join(unknown)}); {again}")
    info, events, doubts = ws.info, _event_doubts(run), []
    parts, marked = [], []
    for row in run.queue.iter_rows(named=True):
        doubt = {k: row[k] for k in ("kind", "time_s", "end_s", "reason", "why")}
        if row["kind"] == "event":
            doubt |= events[row["time_s"], row["end_s"], row["tracklets"]]
            doubt["answer"], doubt["said"] = _answer_to_event(doubt, answers, run)
        else:
            doubt |= _other_doubt(run, row["kind"], row["tracklets"])
            doubt["answer"] = _answer_to_other(doubt, said_others)
        marked.append(doubt.pop("marked"))
        parts.append(frame_parts(row["time_s"], row["end_s"], info.fps, info.frames, config.review_page))
        doubt["parts"] = len(parts[-1])
        doubts.append(doubt)

    def make(doubt: int, part: int, out: Path) -> None:
        if latest_runs(ws) != folders:
            raise ScoutError(f"{ws.id!r} was analysed again meanwhile; open `scout review {ws.id}` again")
        first, stop = parts[doubt][part]
        render_overlay(ws, config, out, first / info.fps, stop / info.fps, marked[doubt])

    return DoubtSession(
        ws.id, names, doubts, run.teams(doubts, said_teams), make, folder, ws.corrections_path
    )
