"""Append-only log of what people changed (ADR-005): the audit trail, and future training data.

`event` and `team` lines are also applied over the tables (ADR-020). `doubt` lines only keep an answer
(ADR-025). Format: docs/data-model.md.
"""

import json
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, WrapValidator, model_validator

from scout_amador.core.errors import ScoutError
from scout_amador.core.types import UNCERTAIN

#: The kinds of line that a stage applies.
EVENT, TEAM = "event", "team"
#: The kind of line with an answer that no stage applies.
DOUBT = "doubt"

#: What a person can answer about a doubt. UNKNOWN is "I don't know".
YES, NO, UNKNOWN = ANSWERS = ("yes", "no", "unknown")
GivenAnswer = Literal["yes", "no", "unknown"]

#: The doubts that a `doubt` line can be about, and how many people each one has.
PEOPLE_IN_DOUBT = {"id_switch": 2, "short_track": 1, "ball_gap": 0}

Reviewed = Literal["pass", "turnover", "possession_change"]
Candidate = Literal["pass_candidate", "turnover_candidate"]
Pixel = Annotated[float, Field(allow_inf_nan=False)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Place(_Model):
    """Points at a person: the centre of their box at that time, in source pixels."""

    time_s: float = Field(ge=0, allow_inf_nan=False)
    x: Pixel
    y: Pixel


class Side(Place):
    """One of the two people of an event, with their team."""

    team: str


class Event(_Model):
    type: Reviewed | Candidate
    from_: Side = Field(alias="from")
    to: Side

    @model_validator(mode="after")
    def _consistent(self) -> "Event":
        if self.to.time_s <= self.from_.time_s:
            raise ValueError("the time of `to` must be after that of `from`")
        teams = (self.from_.team, self.to.team)
        if UNCERTAIN not in teams:
            same = teams[0] == teams[1]
            if (self.type.startswith("pass") and not same) or (self.type.startswith("turnover") and same):
                raise ValueError(f"a {self.type} can't go from {teams[0]} to {teams[1]}")
        return self


class ReviewedEvent(Event):
    """What a person said, so it is no longer a candidate."""

    type: Reviewed


def _or_unknown(value: object, check: Callable[[object], object]) -> object:
    # Not a union of types: its errors would name the type beside the field.
    return value if value == UNKNOWN else check(value)


class EventCorrection(_Model):
    at: str
    kind: Literal["event"]
    before: Event
    #: None: the person said that it is no event. UNKNOWN: they couldn't tell, so it stays a candidate.
    after: Annotated[ReviewedEvent | None, WrapValidator(_or_unknown)]


class TeamCorrection(Place):
    at: str
    kind: Literal["team"]
    before: str
    after: str


class DoubtCorrection(_Model):
    """An answer about tracks or a stretch without the ball."""

    at: str
    kind: Literal["doubt"]
    doubt: Literal["id_switch", "short_track", "ball_gap"]
    time_s: float = Field(ge=0, allow_inf_nan=False)
    end_s: float = Field(ge=0, allow_inf_nan=False)
    people: list[Place]
    #: None: it had no answer yet.
    before: GivenAnswer | None
    after: GivenAnswer

    @model_validator(mode="after")
    def _consistent(self) -> "DoubtCorrection":
        if self.end_s < self.time_s:
            raise ValueError("end_s can't be before time_s")
        if len(self.people) != PEOPLE_IN_DOUBT[self.doubt]:
            raise ValueError(f"people: {self.doubt} needs {PEOPLE_IN_DOUBT[self.doubt]}")
        return self


def append(log: Path, kind: str, changes: Iterable[dict]) -> int:
    """Add one line per change. Existing lines are never rewritten."""
    now = datetime.now(UTC).isoformat(timespec="seconds")
    lines = [json.dumps({"at": now, "kind": kind, **c}, ensure_ascii=False) for c in changes]
    if lines:
        with open(log, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return len(lines)


def read(log: Path) -> list[dict]:
    if not log.exists():
        return []
    lines = []
    for number, raw in enumerate(log.read_bytes().split(b"\n"), 1):
        if not raw.strip():
            continue
        try:
            line = json.loads(raw.decode("utf-8"))
        except ValueError as e:
            raise ScoutError(f"{log}, line {number}: not valid JSON: {e}") from e
        if not isinstance(line, dict):
            raise ScoutError(f"{log}, line {number}: not a JSON object")
        lines.append(line)
    return lines


def read_events(lines: Iterable[dict], teams: Sequence[str]) -> list[EventCorrection]:
    """The `event` lines, checked. `teams` are the names in this game."""
    found = []
    for line in lines:
        c = _parse(EventCorrection, line)
        events = [e for e in (c.before, c.after) if isinstance(e, Event)]
        _check_teams(line, [side.team for e in events for side in (e.from_, e.to)], teams)
        found.append(c)
    return found


def read_teams(lines: Iterable[dict], teams: Sequence[str]) -> list[TeamCorrection]:
    """The `team` lines, checked. `teams` are the names in this game."""
    found = []
    for line in lines:
        c = _parse(TeamCorrection, line)
        _check_teams(line, [c.before, c.after], teams)
        found.append(c)
    return found


def read_doubts(lines: Iterable[dict]) -> list[DoubtCorrection]:
    """The `doubt` lines, checked."""
    return [_parse(DoubtCorrection, line) for line in lines]


def _parse[M: _Model](model: type[M], line: dict) -> M:
    try:
        return model.model_validate(line)
    except ValidationError as e:
        problems = (f"{'.'.join(map(str, p['loc'])) or 'line'}: {p['msg']}" for p in e.errors())
        raise _refused(line, "; ".join(problems)) from e


def _check_teams(line: dict, used: Iterable[str], teams: Sequence[str]) -> None:
    if unknown := sorted(set(used) - {*teams, UNCERTAIN}):
        raise _refused(line, f"unknown team {', '.join(unknown)}; known: {', '.join([*teams, UNCERTAIN])}")


def _refused(line: dict, why: str) -> ScoutError:
    return ScoutError(
        f"corrections.jsonl, {line.get('kind')} line of {line.get('at', 'unknown time')}: {why}"
    )
