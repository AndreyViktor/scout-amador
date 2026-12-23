"""Domain vocabulary shared by every module. See docs/glossary.md."""

from enum import StrEnum

#: Team of a player whose colours can't be told. Never replaced by a guess.
UNCERTAIN = "uncertain"


class State(StrEnum):
    """How sure we are of a record, and why (ADR-005)."""

    DETECTED = "detected"  # seen directly by a model in that frame
    INFERRED = "inferred"  # derived: interpolated, voted, or produced by a rule
    REVIEWED = "reviewed"  # confirmed or corrected by a person
    UNAVAILABLE = "unavailable"  # we don't know, and say so


class Visibility(StrEnum):
    """Whether the ball can be seen in a labelled frame."""

    VISIBLE = "visible"
    HIDDEN = "hidden"  # in play, but can't be seen
    OUT = "out"  # out of the frame
    UNKNOWN = "unknown"  # not judged yet


class LabelStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"


class Source(StrEnum):
    """Which method produced a ball candidate."""

    DETECTOR = "detector"
    MOTION = "motion"
